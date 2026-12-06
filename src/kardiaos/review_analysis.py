"""Exploratory review, exact common window, independent result availability."""
import json,uuid,time
import numpy as np
from .research import catalog,inspect_window
from .processing import profile_info,model_values,scope,empirical
from .orientation import evidence_state,normal_signs
from .measurements import empty
from .global_median import analyze as analyze_medians, VERSION
from .review_window import select_window, trace_window
from .review_signal import PIPELINE_VERSION
from .hypotheses import merge_hypotheses,visible_hypotheses
from .rule_analysis import classify, inconclusive
from . import __version__

def json_value(value):
    if isinstance(value,np.ndarray):return json_value(value.tolist())
    if isinstance(value,np.generic):return json_value(value.item())
    if isinstance(value,dict):return {str(k):json_value(v) for k,v in value.items()}
    if isinstance(value,(list,tuple)):return [json_value(v) for v in value]
    if isinstance(value,float) and not np.isfinite(value):raise ValueError('Nonfinite analysis result')
    return value

def analyze_review(recording,emit,cancelled,infer,qt_infer=None,offset=0.,duration=None,include_models=False):
    from .automatic_analysis import analysis_key,Cancelled
    began=time.perf_counter()
    r=recording;key=analysis_key(r) if r is not None else None
    request=scope(r,offset,duration)
    result=dict(status='running',mode='normal',version=__version__,run_id=uuid.uuid4().hex,source_key=key,scope=request,
        evidence=evidence_state(r),operational_profile=profile_info(r),clinical_validation=False,
        measurements=empty('Análise em preparação.'),scenarios=[],unavailable=[],representative={},hypotheses=[],
        qtc_label='QTc: erro na estimativa',selected_lead=None,report_window=None,analysis_segment=None,
        exploratory_policy=dict(id=VERSION,confidence_calibrated=False,clinical_qualification=False),
        review_pipeline=dict(id=PIPELINE_VERSION,phase='zero phase on completed native-time segments',filters=r.config.to_dict() if r else {}))
    def progress(text):emit(dict(kind='progress',value=text))
    try:
        if cancelled():raise Cancelled()
        try:
            window = trace_window(r, offset, duration)
        except ValueError as exc:
            reason = str(exc)
            result.update(status='completed', reason=reason, reportable=False, classification=inconclusive(reason),
                          measurements=empty(reason), unavailable=[dict(model=k, reason=reason) for k in catalog()['models']])
            emit(dict(kind='measurements',value=result['measurements']));return json_value(result)
        progress('Alinhando o trecho contínuo e estimando limites globais nas medianas')
        m,representatives,audit,qtc_label=analyze_medians(r,cancelled)
        segment = audit['segment']
        candidates = []
        if segment is not None:
            window, candidates = select_window(r, window, segment, cancelled, progress, offset, duration)
        window['analysis_eligible'] &= bool(representatives)
        result.update(measurements=m,representative=representatives,alignment=audit,analysis_segment=segment,
                      report_window=window,selected_lead='I',qtc_label=qtc_label,reportable=True,
                      trace_only=not window['analysis_eligible'],
                      window_selection=dict(candidates=candidates,criterion='joint QRS repeatability and contrast in the analysis segment'),
                      qt=dict(method=VERSION,source='global_medians_only',neural_segmenter_used=False))
        emit(dict(kind='measurements',value=m))
        if not representatives:
            reason = audit.get('reason') or 'Sem batimentos completos suficientes no trecho analisado.'
            result.update(status='completed', classification=inconclusive(reason),
                          unavailable=[dict(model=k, reason=reason) for k in catalog()['models']])
            return json_value(result)
        result['templates_complete']=True
        classification=classify(r,m,representatives)
        result['classification']=classification
        result['hypotheses']=[dict(label=v['label'],model='Regras exploratórias',rule_id=v['id']) for v in classification['findings']]
        if not include_models:
            result.update(status='completed',elapsed_seconds=time.perf_counter()-began,models_requested=False)
            return json_value(result)
        result['models_requested']=True
        if not window['analysis_eligible']:
            result.update(status='completed', elapsed_seconds=time.perf_counter()-began,
                          unavailable=[dict(model=k, reason=window['reason']) for k in catalog()['models']])
            return json_value(result)
        a,b=window['first_sample'],window['last_sample_exclusive']
        for model,spec in catalog()['models'].items():
            if cancelled():raise Cancelled()
            check=inspect_window(r,model,window['offset_seconds'],require_calibration=False)
            signs_normal=normal_signs(r,model)
            if check['status']!='ready' or signs_normal is None or check.get('first_sample')!=a or check.get('last_sample')!=b:
                reason='; '.join(check.get('reasons',[])) or 'Derivações/convenção indisponíveis na janela comum.'
                value=dict(model=model,reason=reason);result['unavailable'].append(value);emit(dict(kind='unavailable',value=value));continue
            item=dict(model=model,name=spec['name'],leads=spec['leads'],hypothesis='Sinal preservado' if empirical(r) else 'Convenção referenciada',
                offset_seconds=window['offset_seconds'],duration_seconds=window['duration_seconds'],first_sample=a,last_sample_exclusive=b,
                mode='normal',raw_multipliers=signs_normal,evidence=result['evidence'],operational_profile=result['operational_profile'],
                source_key=key,status='synthetic' if r.meta.get('synthetic') else 'unvalidated_experiment',scores=[])
            progress(spec['name'])
            try:
                response=infer(model,model_values(r,model,a,b),cancelled)
                item.update(scores=response['scores'],checkpoint_sha256=response['checkpoint_sha256'],preprocessing=response['preprocessing'],
                    runtime=response['runtime'],elapsed_seconds=response.get('elapsed_seconds'),cached=False)
            except (OSError,ValueError,KeyError,TypeError) as exc:item.update(status='unavailable',reason=str(exc))
            result['scenarios'].append(item);emit(dict(kind='scenario',value=item))
        merged=merge_hypotheses(result['scenarios'],a,b,catalog())
        result.update(neural_hypotheses=visible_hypotheses(merged),hypothesis_provenance=merged,status='completed',elapsed_seconds=time.perf_counter()-began)
    except Cancelled:result.update(status='cancelled',hypotheses=[],qtc_label='QTc: erro na estimativa')
    return json_value(result)
