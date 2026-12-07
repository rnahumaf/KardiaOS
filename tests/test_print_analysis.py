import io,time
import numpy as np
import pytest
from pypdf import PdfReader
from PySide6.QtWidgets import QApplication
from kardiaos.automatic_analysis import automatic_analysis,Cancelled
from kardiaos.report import page_plan,pdf_bytes
from kardiaos.preview import PrintPreview
from test_measurements import signal_record
from test_automatic_analysis import fake_infer
from test_analysis_dialog import wait


def test_p_only_measurement_reaches_the_report_without_filling_pr_or_qrs(monkeypatch):
    r = signal_record()
    r.review_as_di = True
    monkeypatch.setattr('kardiaos.global_median.dsp.preprocess', lambda x: np.zeros_like(x))
    a = automatic_analysis(r)
    metrics = a['measurements']['metrics']
    assert metrics['p_duration']['value'] == pytest.approx(100, abs=25)
    assert all(metrics[key]['value'] is None for key in ('pr', 'qrs_duration', 'qt', 'qtc_f'))
    assert a['classification']['status'] == 'partial' and not a['classification']['sinus_supported']
    text = PdfReader(io.BytesIO(pdf_bytes(r, analysis=a))).pages[0].extract_text()
    assert 'Onda P identificada na mediana de DI' in text
    assert f"P: {metrics['p_duration']['value']:g} ms" in text
    assert 'PR: indisponível' in text and 'QRS: indisponível' in text

def test_one_sheet_has_patient_timestamp_and_all_supported_intervals_without_scores():
    r=signal_record()
    r.meta.update(patient_name='Paciente Teste da Conceição', recorded_at='2025-03-04T14:27:01-03:00')
    a=automatic_analysis(r,infer=fake_infer);plan=page_plan(r,layout='di',analysis=a)
    assert len(plan['rows'])==3 and plan['end']-plan['start']==pytest.approx(30)
    first, second, last = plan['rows']
    assert [first['duration'], second['duration']] == pytest.approx([11.16]*2)
    assert last['template_x'] + last['template_side'] == pytest.approx(plan['content_bounds'][2]-3)
    assert last['data_x'] + last['grid_width'] == pytest.approx(last['template_x']-3)
    assert last['duration'] * 25 < last['grid_width']
    text=PdfReader(io.BytesIO(pdf_bytes(r,layout='di',analysis=a))).pages[0].extract_text()
    assert 'Paciente: Paciente Teste da Conceição' in text
    assert 'Gravado em 04/03/2025 14:27:01' in text
    assert 'DI 0.000–30.000 s' in text
    offset = a['report_window']['offset_seconds']
    assert f'Janela automática {offset:.3f}–{offset+10:.3f} s' in text
    metrics = next(line for line in text.splitlines() if 'FC: 60 bpm' in line)
    for term in ('P:', 'PR:', 'QRS:', 'QT:', 'QTcF:', 'Fridericia'):
        assert term in metrics
    assert 'PR prolongado; possível atraso de condução AV' in text
    assert 'QTc:' not in text and '0.2500' not in text
    assert not a['scenarios']
    assert a['classification']['summary'] in text


def test_long_di_keeps_late_automatic_window_and_median_on_the_page():
    r = signal_record(seconds=81)
    r.review_as_di = True
    a = automatic_analysis(r, infer=fake_infer, offset=70, duration=10)
    plan = page_plan(r, speed=50, analysis=a)
    assert plan['layout'] == 'di' and len(plan['rows']) == 6
    assert plan['first'] < a['report_window']['first_sample']
    assert plan['last'] == a['report_window']['last_sample_exclusive'] == r.n
    assert plan['end']-plan['start'] > 30 and plan['remaining_seconds'] > 0
    last = plan['rows'][-1]
    assert last['template'] == a['representative']['I'] and last['template_side'] >= 48
    assert last['template_x'] + last['template_side'] == pytest.approx(plan['content_bounds'][2]-3)
    for row in plan['rows'][:-1]:
        assert not row['template']
        if row['top'] - row['h'] < last['template_bottom'] + last['template_side']:
            assert row['data_x'] + row['grid_width'] < last['template_x']


def test_short_di_uses_full_width_above_a_median_that_fits_its_own_row():
    r = signal_record(seconds=14)
    r.review_as_di = True
    a = automatic_analysis(r)
    plan = page_plan(r, speed=50, analysis=a)
    first, second, last = plan['rows']
    assert [first['duration'], second['duration']] == pytest.approx([274/50]*2)
    assert last['template'] and last['h'] >= last['template_side']
    assert last['duration'] == pytest.approx(13-2*274/50)

def test_short_blocked_and_poor_quality_trace_only():
    r=signal_record(seconds=4);a=automatic_analysis(r,infer=fake_infer)
    with pytest.raises(ValueError,match='10 s'):pdf_bytes(r,analysis=a)
    r=signal_record(noise=.7);r.meta['created']='2025-03-04T14:27:01-03:00'
    a=automatic_analysis(r,infer=fake_infer);text=PdfReader(io.BytesIO(pdf_bytes(r,analysis=a,gain=5))).pages[0].extract_text()
    assert 'Somente traçado' in text
    assert 'Gravado em 04/03/2025 14:27:01' in text and 'Paciente:' not in text
    for term in ['QTcF:','FC:','Hipóteses','QRS:']:assert term not in text

def test_preview_automatically_runs_caches_and_cancels(monkeypatch):
    app=QApplication.instance();monkeypatch.setattr('kardiaos.analysis_dialog.automatic_analysis',lambda r,emit,cancel,**kw:automatic_analysis(r,emit,cancel,fake_infer,**kw))
    r=signal_record();p=PrintPreview(r);assert not p.save_button.isEnabled()
    wait(app,lambda:p.analysis['status']=='completed' and not p.thread.isRunning(),seconds=20)
    assert p.save_button.isEnabled() and p.analysis is r._automatic_analysis;p.close();p=PrintPreview(r)
    assert p.thread is None and p.save_button.isEnabled();p.close()
    def slow(key,values,cancel):
        while not cancel():time.sleep(.01)
        raise Cancelled()
    monkeypatch.setattr('kardiaos.analysis_dialog.automatic_analysis',lambda r,emit,cancel,**kw:automatic_analysis(r,emit,cancel,slow,include_models=True,**kw))
    p=PrintPreview(signal_record());p.show();app.processEvents();p.reject()
    wait(app,lambda:not p.thread.isRunning() and not p.isVisible(),seconds=20);assert p.analysis['status']=='cancelled'

def test_changed_amplitude_or_signal_never_reuses_stale_analysis():
    from kardiaos.automatic_analysis import cache_analysis
    r=signal_record();cache_analysis(r,automatic_analysis(r,infer=fake_infer));r.meta['mv_per_count']*=2
    p=PrintPreview(r,autostart=False);assert p.analysis['status']=='running' and not p.save_button.isEnabled();p.close()
