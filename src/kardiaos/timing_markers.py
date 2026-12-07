"""Annotations tied to original recording samples."""
from typing import NamedTuple
import numpy as np
from .finding_review import effective_exclusions


BEAT_INK = '#96451e'
BEAT_LABELS = {'premature': 'Prematuro', 'qrs': 'QRS distinto', 'p': 'P distinta', 't': 'T distinta'}


class MarkedBeat(NamedTuple):
    sample: int
    kind: str
    ordinal: int | None


def marked_beats(analysis):
    if not analysis or analysis.get('status') != 'completed' or analysis.get('trace_only'):
        return []
    alignment = analysis.get('measurements', {}).get('alignment', {})
    rhythm = alignment.get('rhythm', {})
    numbers = {sample: index for index, sample in enumerate(rhythm.get('detected_peaks', []), 1)}
    kinds = {item['sample']: item['wave'] for item in effective_exclusions(alignment)
             if item.get('wave') in ('qrs', 'p', 't')}
    for event in rhythm.get('premature', {}).get('events', []):
        kinds[event['sample']] = 'premature'
    return [MarkedBeat(sample, kinds[sample], numbers.get(sample)) for sample in sorted(kinds)]


def beat_outlines(beats, first, times, values, speed, gain):
    """Size each hollow marker in mm around the displayed QRS on this lead."""
    outlines = []
    for beat in beats:
        index = beat.sample - first
        if not 0 <= index < len(values) or not np.isfinite(values[index]):
            continue
        timestamp = times[index]
        a, b = np.searchsorted(times, [timestamp-.10, timestamp+.10])
        neighborhood = values[a:b]
        finite = neighborhood[np.isfinite(neighborhood)]
        low, high = finite.min(), finite.max()
        outlines.append((beat, timestamp, (low+high)/2, max(2.5, .14*speed), max(2.5, (high-low)*gain/2 + 1.2)))
    return outlines

def p_intervals(analysis,lead,first,last):
    if not analysis or analysis.get('status')!='completed' or analysis.get('trace_only') or lead!=analysis.get('selected_lead'):return []
    root=analysis.get('measurements',{});items=[root]+root.get('additional_leads',[])
    measurement=next((m for m in items if m.get('lead')==lead),{})
    if measurement.get('metrics',{}).get('p_duration',{}).get('value') is None:return []
    # Global markers belong to the median only, never invented on individual beats.
    if measurement.get('global_intervals'):return []
    window=analysis.get('report_window') or {};a=window.get('first_sample',0);b=window.get('last_sample_exclusive',0)
    points=[]
    for beat in measurement.get('fiducials',[]):
        on,off=beat.get('pon'),beat.get('poff')
        if isinstance(on,int) and isinstance(off,int) and max(a,first)<=on<off<min(b,last):
            points.append(dict(on=on,off=off,r=beat['r'],duration_ms=(off-on)/300*1000,lead=lead,method=measurement.get('method_version')))
    return points
