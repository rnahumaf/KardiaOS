"""Capture-local decisions on individual waveform findings."""
from collections import Counter
from datetime import datetime, timezone

from .orientation import capture_digest


KINDS = {'premature', 'qrs', 'p', 't'}
DECISIONS = {'confirmed', 'dismissed', 'artifact'}


def load_review(recording, segment, peaks, method):
    layout = segment['layout']
    basis = dict(signal=capture_digest(recording), first=segment['first_sample'],
                 last=segment['last_sample_exclusive'], method=method)
    state = dict(layout=layout, basis=basis, items=[])
    reviews = recording.meta.get('finding_reviews')
    saved = reviews.get(layout) if isinstance(reviews, dict) else None
    if not isinstance(saved, dict) or saved.get('schema') != 1 or saved.get('basis') != basis:
        return state, {}
    entries = saved.get('items')
    if not isinstance(entries, list):
        return state, {}
    detected = set(peaks)
    valid = {}
    for item in entries:
        if (isinstance(item, dict) and type(item.get('sample')) is int and item['sample'] in detected
                and isinstance(item.get('kind'), str) and item['kind'] in KINDS
                and type(item.get('ventricular')) is bool and isinstance(item.get('decision'), str)
                and item['decision'] in DECISIONS):
            valid[item['sample']] = {k: item[k] for k in ('sample', 'kind', 'ventricular', 'decision')}
    return state, valid


def apply_decisions(alignment, state, saved, original_peaks):
    premature = alignment['rhythm']['premature']
    proposals = {v['sample']: (v['wave'], False) for v in alignment['excluded'] if v['wave'] in KINDS}
    proposals.update({e['sample']: ('premature', bool(e['ventricular_pattern'])) for e in premature['events']})
    # An artifact is absent from the reviewed QRS sequence. Keep its original proposal available to undo.
    items = {sample: item.copy() for sample, item in saved.items() if item['decision'] == 'artifact'}
    dismissed = set()
    for sample, (kind, ventricular) in proposals.items():
        old = saved.get(sample, {})
        decision = old.get('decision') if (old.get('kind'), old.get('ventricular')) == (kind, ventricular) else None
        items[sample] = dict(sample=sample, kind=kind, ventricular=ventricular, decision=decision)
        if old and decision is None:
            items[sample]['proposal_changed'] = True
        if decision == 'dismissed':
            dismissed.add(sample)
    for ordinal, sample in enumerate(original_peaks, 1):
        if sample in items:
            state['items'].append(dict(items[sample], ordinal=ordinal))
    alignment['finding_review'] = state
    if dismissed:
        premature['events'] = [e for e in premature['events'] if e['sample'] not in dismissed]
        premature['unresolved'] = [s for s in premature['unresolved'] if s not in dismissed]


def effective_exclusions(alignment):
    dismissed = {v['sample'] for v in alignment.get('finding_review', {}).get('items', [])
                 if v['decision'] == 'dismissed'}
    return [v for v in alignment.get('excluded', []) if v['sample'] not in dismissed]


def review_of(analysis):
    state = (analysis or {}).get('measurements', {}).get('alignment', {}).get('finding_review', {})
    if state and analysis.get('trace_only'):
        return dict(state, items=[v for v in state['items'] if v['decision']])
    return state


def save_decisions(recording, analysis, decisions):
    from .automatic_analysis import analysis_key
    if analysis.get('source_key') != analysis_key(recording):
        raise ValueError('A captura mudou. Reabra a revisão dos achados.')
    state = review_of(analysis)
    items = {v['sample']: v for v in state.get('items', [])}
    if (not items or not decisions.keys() <= items.keys()
            or any(v not in DECISIONS for v in decisions.values())):
        raise ValueError('A decisão precisa corresponder a um achado desta captura.')
    if decisions == {s: v['decision'] for s, v in items.items() if v['decision']}:
        return False
    prior = recording.meta.get('finding_reviews')
    reviews = dict(prior) if isinstance(prior, dict) else {}
    if decisions:
        entries = [dict(sample=s, kind=items[s]['kind'], ventricular=items[s]['ventricular'], decision=d)
                   for s, d in sorted(decisions.items())]
        reviews[state['layout']] = dict(schema=1, basis=state['basis'], items=entries,
            reviewed_at=datetime.now(timezone.utc).isoformat(timespec='seconds'))
    else:
        reviews.pop(state['layout'], None)
    if reviews:
        recording.meta['finding_reviews'] = reviews
    else:
        recording.meta.pop('finding_reviews', None)
    return True


def proposal_text(item):
    if item['kind'] == 'premature':
        return ('Batimento prematuro de QRS distinto, compatível com extrassístole ventricular.'
                if item['ventricular'] else 'Batimento prematuro de QRS distinto.')
    return {'p': 'Onda P com morfologia distinta.', 't': 'Onda T com morfologia distinta.',
            'qrs': 'QRS com morfologia distinta.'}[item['kind']]


def review_summary(analysis):
    items = review_of(analysis).get('items', [])
    counts = Counter(v['decision'] for v in items)
    if not any(counts[key] for key in DECISIONS):
        return ''
    kinds = Counter(v['kind'] for v in items if v['decision'] == 'confirmed')
    labels = {'premature': ('batimento prematuro', 'batimentos prematuros'), 'qrs': ('QRS distinto', 'QRS distintos'),
              'p': ('onda P distinta', 'ondas P distintas'), 't': ('onda T distinta', 'ondas T distintas')}
    confirmed = ', '.join(f'{n} {labels[k][n != 1]}' for k, n in kinds.items())
    parts = ['Confirmados: ' + (confirmed or '0')]
    parts.append(f"Descartados: {counts['dismissed'] + counts['artifact']}")
    if counts['artifact']:
        parts[-1] += f" ({counts['artifact']} por onda T ou artefato)"
    if counts[None]:
        parts.append(f"Pendentes: {counts[None]}")
    return 'Revisão manual dos achados · ' + ' · '.join(parts)
