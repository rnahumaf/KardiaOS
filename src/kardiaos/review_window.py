"""Automatic synchronized 10 s selection, blind to model scores and QT values."""
import numpy as np

from .signal import FS

MIN_ANALYSIS_SECONDS = 10
WINDOW_SAMPLES = MIN_ANALYSIS_SECONDS * FS
TOO_SHORT = 'Tempo insuficiente para análise (<10 s).'

T_FLAGS={'T_contrast_absent_or_low','T_dispersion_blurring','possible_T_alternation','T_polarity_disagreement'}

def signal_features(entries):
    result={}
    for lead,entry in entries.items():
        q=entry['quality'];template=entry['template'];groups=template['groups'];g=groups[0] if groups else None
        enough=bool(g and g['n_beats']>=5 and g['n_beats']>=.5*template.get('eligible_beats',0))
        flags=sorted(T_FLAGS.intersection(g['reasons'])) if g else ['no_group']
        result[lead]=dict(signal_eligible=q['eligible'],repolarization_stable=enough and not flags,
            signal_quality_score=q['score'],waveform_flags=flags)
    return result

def select_lead(entries):
    features=signal_features(entries);valid=[l for l,v in features.items() if v['signal_eligible']]
    lead=max(valid,key=lambda l:(features[l]['repolarization_stable'],features[l]['signal_quality_score'],l=='I')) if valid else None
    return lead,features

def rank(entries):
    features=signal_features(entries)
    if not features or not all(v['signal_eligible'] for v in features.values()):return None
    values=[v['signal_quality_score'] for v in features.values()]
    return sum(v['repolarization_stable'] for v in features.values()),min(values),float(np.mean(values))

def recording_scope(r):
    if r is None or not r.n or r.meta.get('start') is None:raise ValueError('Sem gravação para laudo.')
    if r.meta.get('sample_rate')!=FS:raise ValueError('Frequência incompatível.')
    times=r.times[:r.n]
    if not np.isfinite(times).all() or np.any(np.diff(times)<=0):raise ValueError('Base temporal inválida.')
    begin=float(r.meta['start']);end=min(float(r.meta.get('end') or r.last_time),r.last_time)+1/FS
    if end-begin<MIN_ANALYSIS_SECONDS-1e-6:raise ValueError(TOO_SHORT)
    return begin,end

def trace_window(r,offset=0.,duration=None):
    begin,end=recording_scope(r);start=begin+offset;stop=min(end,start+(duration if duration is not None else end-start))
    if stop-start<MIN_ANALYSIS_SECONDS-1e-6:raise ValueError(TOO_SHORT)
    times=r.times[:r.n];a=int(np.searchsorted(times,start-1e-7));b=int(np.searchsorted(times,start+MIN_ANALYSIS_SECONDS-1e-7))
    mode='six' if a<b and (r.effective_modes(a,b)==6).all() else 'di'
    return dict(first_sample=a,last_sample_exclusive=b,offset_seconds=float(offset),duration_seconds=float(MIN_ANALYSIS_SECONDS),
        layout=mode,analysis_eligible=False,reason='Sem janela comum de qualidade suficiente; somente traçado.')

def select_window(r, fallback, segment, cancelled, emit, offset, duration):
    from .automatic_analysis import Cancelled
    from .global_median import shared_peaks,similarity,joint_quality
    from scipy.ndimage import gaussian_filter1d
    begin = float(r.meta['start'])
    times = r.times[:r.n]
    first = max(segment['first_sample'], int(np.searchsorted(times, begin+offset-1e-7)))
    last = segment['last_sample_exclusive']
    if duration is not None:
        last = min(last, int(np.searchsorted(times, begin+offset+duration-1e-7)))
    if last-first < WINDOW_SAMPLES:
        return fallback, []

    layout = segment['layout']
    leads = ['I', 'II'] if layout == 'six' else ['I']
    fallback = dict(fallback, first_sample=first, last_sample_exclusive=first+WINDOW_SAMPLES,
                    offset_seconds=float(times[first]-begin), layout=layout)
    starts = sorted(set(range(first, last-WINDOW_SAMPLES+1, FS)) | {last-WINDOW_SAMPLES})
    candidates=[];best=None;best_rank=None
    for number,a in enumerate(starts):
        if cancelled():raise Cancelled()
        if number%20==0:emit('Selecionando janela comum de 10 s')
        b=a+WINDOW_SAMPLES;raw=r.raw[a:b,:len(leads)].astype(float)
        if not joint_quality(raw):continue
        # Select a continuous display/model window, without delineating any
        # individual wave or letting derived low-amplitude leads veto medians.
        peaks,filtered=shared_peaks(raw)
        complete=[p for p in peaks if 45<=p<len(raw)-46]
        if len(complete)<3:continue
        curves=np.stack([filtered[p-45:p+46] for p in complete]);median=np.median(curves,axis=0)
        repeat=float(np.median([similarity(curve,median) for curve in curves]))
        noise=float(np.median(abs(raw-gaussian_filter1d(raw,1,axis=0))))
        contrast=float(np.linalg.norm(np.ptp(median,axis=0))/max(noise,1e-8))
        score=(repeat,min(contrast,1000.)) if repeat>=.5 and contrast>=6 else None
        candidates.append(dict(first_sample=a,offset_seconds=float(times[a]-begin),quality_rank=score))
        if score is not None and (best_rank is None or score>best_rank):
            best=dict(fallback, first_sample=a, last_sample_exclusive=b, offset_seconds=float(times[a]-begin),
                      analysis_eligible=True, native_leads=leads, reason='')
            best_rank=score
    return best or fallback,candidates

def template_supported(entry):
    groups=entry['template']['groups']
    return bool(entry['quality']['eligible'] and groups and groups[0].get('visual_eligible',groups[0]['technical_eligible']))
