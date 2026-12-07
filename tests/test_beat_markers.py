import io

import numpy as np
import pytest
from pypdf import PdfReader
from PySide6.QtCore import QSettings
from reportlab.lib.units import mm

from kardiaos.app import Window
from kardiaos.automatic_analysis import automatic_analysis
from kardiaos.preview import PrintPreview
from kardiaos.report import DEFAULT_IMAGEABLE, page_plan, pdf_bytes
from kardiaos.timing_markers import MarkedBeat, beat_outlines, marked_beats
from test_rhythm_0160 import premature_record


def pdf_circles(data):
    page = PdfReader(io.BytesIO(data)).pages[0]
    # ReportLab draws an ellipse with four cubic curves ending at its extrema.
    endpoints = [list(map(float, args[-2:])) for args, op in page.get_contents().operations if op == b'c']
    return np.asarray(endpoints).reshape(-1, 4, 2).mean(axis=1) / mm


def test_only_identified_beats_use_the_original_sample_and_order():
    alignment = dict(excluded=[dict(sample=100, wave='p'), dict(sample=200, wave='qrs'), dict(sample=300, wave='t')],
                     incomplete=[dict(sample=400)],
                     rhythm=dict(detected_peaks=[80, 100, 200, 300, 400], rr_pairs=[[300, 400]],
                                 premature=dict(events=[dict(sample=200, center=207)], unresolved=[400])))
    result = dict(status='completed', measurements=dict(alignment=alignment))
    beats = marked_beats(result)
    assert beats == [MarkedBeat(100, 'p', 2), MarkedBeat(200, 'premature', 3), MarkedBeat(300, 't', 4)]
    times = np.arange(100, 300) / 300
    values = np.zeros(len(times))
    values[0] = np.nan
    assert [v[0] for v in beat_outlines(beats, 100, times, values, 25, 10)] == [beats[1]]
    assert not marked_beats(dict(result, trace_only=True))
    assert not marked_beats(dict(result, status='running'))
    assert not marked_beats(dict(status='completed', measurements={}))


@pytest.mark.parametrize('raw', [False, True])
def test_pdf_circles_match_native_beats_even_outside_the_report_window(raw):
    r = premature_record()
    result = automatic_analysis(r)
    beats = marked_beats(result)
    assert len(beats) == 2
    window = result['report_window']
    inside = [b for b in beats if window['first_sample'] <= b.sample < window['last_sample_exclusive']]
    assert len(inside) == 1
    for layout in ('di', 'six'):
        plan = page_plan(r, raw=raw, layout=layout, analysis=result)
        expected = []
        for row in plan['rows']:
            for beat in beats:
                if row['first'] <= beat.sample < row['last']:
                    x = row['data_x'] + (r.times[beat.sample] - row['start']) * 25
                    first, last = row['first'], row['last']
                    outlines = beat_outlines([beat], first, r.times[first:last], plan['values'][first:last, row['lead']], 25, 10)
                    expected.append([x, row['baseline'] + outlines[0][2]*10])
        assert len(expected) == (2 if layout == 'di' else 6)
        pdf = pdf_bytes(r, raw=raw, layout=layout, analysis=result)
        np.testing.assert_allclose(pdf_circles(pdf), expected, atol=.001)
        text = PdfReader(io.BytesIO(pdf)).pages[0].extract_text()
        assert 'Círculo contínuo' in text
        assert ('Fora do trecho impresso: 1' in text) == (layout == 'six')
        plain = pdf_bytes(r, raw=raw, layout=layout, analysis=result, circle_beats=False)
        assert not len(pdf_circles(plain))
        assert 'Círculo' not in PdfReader(io.BytesIO(plain)).pages[0].extract_text()


def test_selector_positions_trace_and_switch_controls_export_and_preview(qt_application, tmp_path, monkeypatch):
    r = premature_record()
    r.review_as_di = True
    result = automatic_analysis(r)
    settings = QSettings(str(tmp_path/'display.ini'), QSettings.Format.IniFormat)
    w = Window(settings=settings)
    w.recording = w.paper.recording = r
    w.paper.cursor = r.last_time
    w.paper.overlay = ''
    w.show()
    w.background_result(r, result)
    qt_application.processEvents()
    assert w.circle_beats.isChecked() and w.beat_selector.count() == 2
    assert '9º · 8,10 s · Prematuro' == w.beat_selector.itemText(0)
    w.replaying = True
    w.beat_selector.setCurrentIndex(0)
    w.beat_selector.activated.emit(0)
    duration = w.paper.trace_layout(w.paper.current_templates())[-1]
    assert not w.replaying and w.paper.cursor == pytest.approx(r.times[w.beat_selector.itemData(0)] + duration/2)
    marked = w.paper.grab().toImage()
    assert len(pdf_circles(w.report())) == 2
    w.circle_beats.click()
    assert marked != w.paper.grab().toImage()
    assert w.beat_selector.isHidden() and not w.paper.circle_beats and not w.dirty
    assert not settings.value('display/circle_beats', True, type=bool) and not len(pdf_circles(w.report()))
    previews = []
    monkeypatch.setattr(PrintPreview, 'imageable', lambda self: DEFAULT_IMAGEABLE)
    monkeypatch.setattr(PrintPreview, 'exec', lambda self: previews.append(self))
    w.print_report()
    preview, = previews
    assert preview.ready() and not preview.circle_beats.isChecked() and not len(pdf_circles(preview.data))
    preview.circle_beats.click()
    assert len(pdf_circles(preview.data)) == 2 and not w.circle_beats.isChecked()
    w.circle_beats.click()
    w.refresh_measure_panel()
    assert w.beat_selector.isHidden() and not w.beat_selector.count()
