import io

import numpy as np
import pytest
from pypdf import PdfReader
from PySide6.QtWidgets import QDialog

from kardiaos.automatic_analysis import automatic_analysis, cache_analysis, cached_analysis
from kardiaos.finding_editor import FindingEditor, review_findings
from kardiaos.finding_review import review_of, review_summary, save_decisions
from kardiaos.preview import PrintPreview
from kardiaos.recording import load_recording, save_recording
from kardiaos.report import pdf_bytes
from kardiaos.timing_markers import marked_beats
from qt_synthetics import pulse
from test_analysis_dialog import wait
from test_beat_markers import pdf_circles
from test_main_flows_0110 import attach, window
from test_measurements import signal_record
from test_rhythm_0160 import premature_record


def with_false_peak():
    record = signal_record()
    # An extra deflection between two real QRS complexes, 8.60 s and 9.60 s.
    wave = pulse(record.times[:record.n], 8.98, .13, 1.)[:, None] * np.array([-.95, 1.1])
    record.raw[:record.n] += (4*np.rint(wave*5000/4)).astype(np.int16)
    return record


def test_reviewed_and_pending_findings_reach_report_and_can_be_restored(tmp_path):
    r = premature_record()
    result = automatic_analysis(r)
    first, second = [v.sample for v in marked_beats(result)]
    assert cache_analysis(r, result) and not review_summary(result)
    save_decisions(r, result, {first: 'confirmed'})
    assert cached_analysis(r) is None
    partial = automatic_analysis(r)
    assert [v.sample for v in marked_beats(partial)] == [first, second]
    assert 'Pendentes: 1' in review_summary(partial)
    premature = next(f for f in partial['classification']['findings'] if f['id'] == 'premature')
    assert 'extrassístoles ventriculares' in premature['interpretation']
    save_decisions(r, partial, {first: 'confirmed', second: 'dismissed'})
    changed = automatic_analysis(r)
    assert [v.sample for v in marked_beats(changed)] == [first]
    assert changed['alignment']['rhythm']['rr_pairs'] == result['alignment']['rhythm']['rr_pairs']
    assert '1 batimento prematuro' in changed['classification']['summary']
    assert '2 batimentos prematuros' not in changed['classification']['summary']
    assert review_of(changed)['items'][1]['decision'] == 'dismissed'
    printed = pdf_bytes(r, analysis=changed, layout='di')
    text = PdfReader(io.BytesIO(printed)).pages[0].extract_text()
    assert len(pdf_circles(printed)) == 1 and review_summary(changed) in text
    assert '2 batimentos prematuros' not in text and 'classificação automáticos' not in text
    file = tmp_path/'synthetic-reviewed.kardia'
    save_recording(file, r)
    reopened = load_recording(file)
    restored = automatic_analysis(reopened)
    assert review_of(restored) == review_of(changed)
    assert not save_decisions(reopened, restored, {first:'confirmed', second:'dismissed'})
    save_decisions(reopened, restored, {})
    original = automatic_analysis(reopened)
    assert 'finding_reviews' not in reopened.meta and original['classification'] == result['classification']


def test_t_interference_removes_only_the_false_qrs_and_recomputes_the_rhythm():
    r = with_false_peak()
    raw = r.raw[:r.n].copy()
    a = automatic_analysis(r)
    false_qrs, = marked_beats(a)
    rr = a['alignment']['rhythm']
    assert r.times[false_qrs.sample] == pytest.approx(8.98) and false_qrs.kind == 'premature'
    assert a['classification']['regular'] is False and a['measurements']['metrics']['qtc_f']['value'] is None
    save_decisions(r, a, {false_qrs.sample: 'artifact'})
    reviewed = automatic_analysis(r)
    rhythm = reviewed['alignment']['rhythm']
    assert rhythm['detected_peaks'] == [k for k in rr['detected_peaks'] if k != false_qrs.sample]
    assert list(map(tuple, rhythm['rr_pairs'])) == list(zip(rhythm['detected_peaks'], rhythm['detected_peaks'][1:]))
    assert np.allclose(rhythm['rr_seconds'], 1.) and reviewed['classification']['regular']
    for lead in [reviewed['measurements'], *reviewed['measurements']['additional_leads']]:
        assert lead['metrics']['heart_rate']['value'] == 60 and lead['metrics']['qtc_f']['value'] == lead['metrics']['qt']['value']
        assert false_qrs.sample not in lead['detected_peaks']
    assert not any(f['id'] in ('irregular', 'premature') for f in reviewed['classification']['findings'])
    assert false_qrs.sample not in [v.sample for v in marked_beats(reviewed)]
    item = next(v for v in review_of(reviewed)['items'] if v['sample'] == false_qrs.sample)
    assert (item['decision'], item['kind']) == ('artifact', 'premature')
    np.testing.assert_array_equal(r.raw[:r.n], raw)
    save_decisions(r, reviewed, {})
    assert automatic_analysis(r)['alignment']['rhythm'] == rr


def test_changed_source_or_layout_cannot_inherit_a_discarded_peak():
    r = with_false_peak()
    a = automatic_analysis(r)
    sample = marked_beats(a)[0].sample
    with pytest.raises(ValueError, match='achado'):
        save_decisions(r, a, {sample+1:'artifact'})
    save_decisions(r, a, {sample:'artifact'})
    with pytest.raises(ValueError, match='mudou'):
        save_decisions(r, a, {})
    r.review_as_di = True
    assert sample in automatic_analysis(r)['alignment']['rhythm']['detected_peaks']
    r.review_as_di = False
    r.raw[20, 0] += 4
    fresh = automatic_analysis(r)
    assert not review_summary(fresh) and sample in fresh['alignment']['rhythm']['detected_peaks']


def test_all_discarded_and_reviewed_morphology_remain_accessible():
    r = with_false_peak()
    baseline = automatic_analysis(r)
    fault = marked_beats(baseline)[0].sample
    save_decisions(r, baseline, {fault:'artifact'})
    updated = automatic_analysis(r)
    shape, = marked_beats(updated)
    assert shape.kind in ('t', 'p', 'qrs')
    choices = {fault:'artifact', shape.sample:'confirmed'}
    save_decisions(r, updated, choices)
    accepted = automatic_analysis(r)
    assert 'Confirmados: 1' in review_summary(accepted) and 'distint' in review_summary(accepted)
    choices[shape.sample] = 'dismissed'
    save_decisions(r, accepted, choices)
    rejected = automatic_analysis(r)
    assert not marked_beats(rejected)
    assert {v['sample']:v['decision'] for v in review_of(rejected)['items']} == choices
    assert shape.sample in rejected['alignment']['rhythm']['detected_peaks']
    printed = pdf_bytes(r, layout='di', analysis=rejected)
    assert not len(pdf_circles(printed)) and 'Descartados: 2' in PdfReader(io.BytesIO(printed)).pages[0].extract_text()


def test_main_review_opens_without_autorun_and_roundtrips_into_preview(qt_application, tmp_path, monkeypatch):
    w = window(tmp_path)
    w.autorun.setChecked(False)
    r = premature_record()
    r.review_as_di = True
    attach(w, r)
    seen = []
    def choose(editor):
        first, second = editor.items
        assert editor.trace.focus_beat.sample == first['sample'] and not editor.previous.isEnabled()
        editor.confirm.click()
        assert editor.trace.focus_beat.sample == second['sample'] and 'Achado 2 de 2' == editor.position.text()
        editor.keep_qrs.trigger()
        assert 'Descartado' in editor.status.text() and editor.apply.isEnabled()
        editor.previous.click()
        assert 'Confirmado' in editor.status.text()
        seen.append(True)
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(FindingEditor, 'exec', choose)
    w.circle_beats.setChecked(False)
    w.finding_button.click()
    wait(qt_application, lambda: bool(seen) and w.dirty and 'Descartados: 1' in w.analysis_context.text())
    result = cached_analysis(r)
    assert result and len(marked_beats(result)) == 1 and w.beat_selector.count() == 1
    assert '1 batimento prematuro' in w.analysis_summary.text()
    assert 'Descartados: 1' in PdfReader(io.BytesIO(w.report())).pages[0].extract_text()
    preview = PrintPreview(r, analysis=result, autostart=False)
    assert preview.ready() and 'Descartados: 1' in PdfReader(io.BytesIO(preview.data)).pages[0].extract_text()

    def cancel(editor):
        assert editor.decisions == editor.original
        editor.reset.click()
        editor.artifact.trigger()
        return QDialog.DialogCode.Rejected
    monkeypatch.setattr(FindingEditor, 'exec', cancel)
    assert not review_findings(r, result, w, w.paper)
    assert cached_analysis(r) is result and review_of(result)['items'][0]['decision'] == 'confirmed'
    preview.close()
    w.dirty = False
    w.close()
