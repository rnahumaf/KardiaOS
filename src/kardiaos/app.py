import argparse
from datetime import datetime
from pathlib import Path
import queue
import sys
import time
import numpy as np
from PySide6.QtCore import Qt, QTimer, QSettings
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QSpinBox, QDoubleSpinBox, QComboBox, QCheckBox, QSlider,
    QFileDialog, QMessageBox, QDialog, QDialogButtonBox, QFormLayout, QFrame, QStyle, QScrollArea, QTableWidget, QHeaderView, QAbstractItemView)
from .ble import Stream
from .signal import FS, MV_PER_COUNT, FilterConfig, Processor, contact_ok, automatic_config
from .recording import Recording, save_recording, load_recording
from .paper import ECGPaper, Ruler, screen_geometry, screen_key
from .timing_markers import BEAT_LABELS, marked_beats
from .finding_review import review_of, review_summary
from .report import pdf_bytes
from .contact import channel_available
from .processing import EMPIRICAL,REFERENCED,DEFAULT_FILTERS,set_profile,profile_id,profile_label
from .automatic_analysis import analysis_key,cache_analysis,cached_analysis
from . import __version__

STYLE = """
QMainWindow, QWidget { background: #f5f7f7; color: #203735; }
QLabel { color: #293d3a; }
QLabel#brand { font-size: 22px; font-weight: 650; letter-spacing: -0.5px; }
QLabel#muted { color: #657672; font-size: 12px; }
QLabel#section { color: #647671; font-size: 11px; font-weight: 650; letter-spacing: 1px; }
QLabel#timer { color: #174d4c; font-size: 26px; font-weight: 500; }
QLabel#status { color: #176a60; font-size: 14px; font-weight: 600; }
QPushButton { background: white; border: 1px solid #d6e0dc; border-radius: 6px; padding: 8px 14px; color: #29423e; }
QPushButton:hover { border-color: #739d92; background: #f6fbf9; }
QPushButton:pressed { background: #e2eee9; }
QPushButton:disabled { color: #a3b0aa; border-color: #e3e8e5; background: #f5f7f6; }
QPushButton#primary { background: #176b5d; color: white; border: 1px solid #176b5d; font-weight: 600; }
QPushButton#primary:hover { background: #125749; }
QPushButton#primary:disabled { background: #9bb9b0; border-color: #9bb9b0; }
QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit { border: 1px solid #d6e0dc; border-radius: 5px; background: white; padding: 6px 8px; min-height: 20px; color: #29423e; }
QComboBox:disabled, QLineEdit:disabled { color: #87988f; background: #eff3f0; }
QLineEdit:focus { border-color: #176b5d; }
QCheckBox { spacing: 8px; color: #29483b; border: 1px solid transparent; border-radius: 4px; padding: 2px; }
QCheckBox:focus { border-color: #176b5d; background: #e7f1eb; }
QCheckBox:disabled { color: #78877f; }
QCheckBox::indicator { width: 17px; height: 17px; border: 2px solid #587565; border-radius: 3px; background: white; }
QCheckBox::indicator:unchecked:hover { border-color: #176b5d; background: #e6f0ea; }
QCheckBox::indicator:checked { border-color: #176b5d; background: #176b5d; image: url(ASSET_ROOT/check.svg); }
QCheckBox::indicator:checked:hover { border-color: #104d42; background: #104d42; }
QCheckBox::indicator:unchecked:disabled { border-color: #9ca9a2; background: #edf0ee; }
QCheckBox::indicator:checked:disabled { border-color: #7e8c84; background: #7e8c84; image: url(ASSET_ROOT/check.svg); }
QSlider::groove:horizontal { height: 4px; background: #dce5df; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #277969; border-radius: 2px; }
QSlider::handle:horizontal { background: #176b5d; width: 12px; margin: -4px 0; border-radius: 6px; }
QFrame#rule { background: #dce5e0; max-height: 1px; }
QDialog { background: #f7f9f7; }
QScrollBar:vertical { background: #edf2ef; width: 9px; margin: 0; }
QScrollBar::handle:vertical { background: #b1c5bc; border-radius: 4px; min-height: 28px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QWidget#shell QPushButton, QDialog#analysisDetails QPushButton { background: #e5eeea; border-color: #9eb8ae; font-weight: 600; }
QWidget#shell QPushButton:hover, QDialog#analysisDetails QPushButton:hover { background: #d5e6de; border-color: #387b68; }
QWidget#shell QPushButton:pressed, QDialog#analysisDetails QPushButton:pressed { background: #bfd9cc; }
QWidget#shell QPushButton:focus, QDialog#analysisDetails QPushButton:focus { border: 2px solid #287a65; padding: 7px 13px; }
QWidget#shell QPushButton:disabled, QDialog#analysisDetails QPushButton:disabled { background: #f0f3f1; border-color: #dfe6e2; color: #a3b0aa; }
QWidget#shell QPushButton#primary, QDialog#analysisDetails QPushButton#primary { background: #176b5d; border-color: #176b5d; color: white; }
QWidget#shell QPushButton#primary:hover, QDialog#analysisDetails QPushButton#primary:hover { background: #125749; }
QWidget#shell QPushButton#primary:disabled, QDialog#analysisDetails QPushButton#primary:disabled { background: #9bb9b0; border-color: #9bb9b0; }
QWidget#controls QComboBox, QDialog#analysisDetails QComboBox { background: #eaf0ed; border: none; border-bottom: 1px solid #b2c5bc; border-radius: 3px; padding: 3px 6px 3px 6px; min-height: 20px; }
QWidget#controls QComboBox:hover, QDialog#analysisDetails QComboBox:hover { background: #dfeae4; border-bottom-color: #43816d; }
QWidget#controls QComboBox:focus, QDialog#analysisDetails QComboBox:focus { background: #e1eee7; border-bottom: 2px solid #176b5d; padding-bottom: 2px; }
QWidget#controls QComboBox:disabled, QDialog#analysisDetails QComboBox:disabled { background: #f0f3f1; color: #8a9891; border-bottom-color: #dae2dd; }
QWidget#controls QComboBox::drop-down, QDialog#analysisDetails QComboBox::drop-down { border: none; width: 22px; }
QWidget#controls QComboBox::down-arrow, QDialog#analysisDetails QComboBox::down-arrow { image: url(ASSET_ROOT/chevron-down.svg); width: 14px; height: 14px; }
QWidget#controls QComboBox QAbstractItemView, QDialog#analysisDetails QComboBox QAbstractItemView { background: white; border: 1px solid #a5bdb2; selection-background-color: #dcece3; selection-color: #174d3f; padding: 3px; }
QWidget#controls QCheckBox { min-height: 23px; }
QDialog#analysisDetails QPushButton { padding: 5px 10px; min-height: 20px; }
QDialog#analysisDetails QPushButton:focus { padding: 4px 9px; }
QDialog#analysisDetails QPushButton:checked { background: #176b5d; color: white; border-color: #176b5d; }
QDialog#analysisDetails QPushButton:checked:hover { background: #125749; }
QDialog#analysisDetails QPushButton#interrupt { background: #fbede6; color: #833d22; border-color: #b98771; }
QDialog#analysisDetails QPushButton#interrupt:hover { background: #f4dacf; }
QDialog#analysisDetails QTabWidget::pane { border: none; border-top: 1px solid #c6d6cd; }
QDialog#analysisDetails QTabBar::tab { background: #eaf0ed; color: #405b4e; border: none; border-bottom: 3px solid transparent; padding: 6px 12px; margin-right: 4px; }
QDialog#analysisDetails QTabBar::tab:hover { background: #dfeae4; }
QDialog#analysisDetails QTabBar::tab:selected { color: #124f40; background: #dcece3; border-bottom-color: #176b5d; font-weight: 600; }
QDialog#analysisDetails QTabBar::tab:focus { border-bottom-color: #176b5d; }
"""
STYLE = STYLE.replace('ASSET_ROOT', (Path(__file__).parent / 'assets').as_posix())


def label(text, name="", wrap=False):
    item = QLabel(text)
    item.setObjectName(name)
    item.setWordWrap(wrap)
    return item


def synthetic_pairs(first, count):
    t = np.arange(first, first + count) / FS
    phase = t % 0.86
    wave = (3600 * np.exp(-((phase - .30) / .013) ** 2)
            - 900 * np.exp(-((phase - .325) / .016) ** 2)
            + 550 * np.exp(-((phase - .50) / .07) ** 2)
            + 270 * np.exp(-((phase - .16) / .04) ** 2))
    noise = 120 * np.sin(2 * np.pi * 60 * t) + 40 * np.sin(2 * np.pi * 87 * t)
    baseline = 600 * np.sin(2 * np.pi * .18 * t)
    return np.column_stack((wave + noise + baseline, .8 * wave - noise + .7 * baseline)).astype(np.int16) & np.int16(-4)


class Window(QMainWindow):
    def __init__(self, demo=False, diagnostic=False, settings=None):
        super().__init__()
        self.demo, self.diagnostic = demo, diagnostic
        self.setWindowTitle(f"KardiaOS {__version__}" + (" — demonstração sintética" if demo else ""))
        self.setWindowIcon(QIcon(str(Path(__file__).parent / "assets" / "app.svg")))
        self.resize(1440, 920)
        self.setMinimumSize(1080, 760)
        self.settings = settings if settings is not None else QSettings("KardiaOS", "KardiaOS")
        self._preferences_ready=False
        self._analysis_thread=None;self._analysis_pending=False;self._closing_analysis=False
        self._requested_review = None
        self._analysis_timer=QTimer(self);self._analysis_timer.setSingleShot(True);self._analysis_timer.setInterval(400);self._analysis_timer.timeout.connect(self.start_background_analysis)
        self.recording = None
        self.stream = None
        self.live = self.replaying = self.dirty = False
        self.stable = 0
        self.second_stable = 0
        self.accepted_wall = None
        self.last_auto = 0
        self.last_stats = 0
        self.replay_clock = 0
        self.replay_offset = 0
        self.stop_reason = ""
        self.pending_finish = False
        self.demo_index = 0
        self._screen_key = ""
        self._captured_reason = ""

        shell = QWidget()
        shell.setObjectName("shell")
        self.setCentralWidget(shell)
        outer = QVBoxLayout(shell)
        outer.setContentsMargins(24, 18, 24, 14)
        outer.setSpacing(14)
        header = QHBoxLayout()
        header.addWidget(label("KardiaOS", "brand"))
        header.addWidget(label("  /  Laboratório de ECG", "muted"))
        header.addStretch()
        self.recorded_time = label('', 'muted')
        self.recorded_time.hide()
        header.addWidget(self.recorded_time)
        header.addSpacing(14)
        header.addWidget(label("DADOS SINTÉTICOS" if demo else "PESQUISA  ·  PROCESSAMENTO LOCAL", "section"))
        outer.addLayout(header)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(9)
        self.start_button = QPushButton("Iniciar")
        self.start_button.setObjectName("primary")
        self.start_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPlay))
        self.start_button.clicked.connect(self.start)
        self.stop_button = QPushButton("Parar")
        self.stop_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaStop))
        self.stop_button.clicked.connect(self.stop)
        self.stop_button.setEnabled(False)
        toolbar.addWidget(self.start_button)
        toolbar.addWidget(self.stop_button)
        toolbar.addSpacing(8)
        toolbar.addWidget(label("Duração", "muted"))
        self.duration = QSpinBox()
        self.duration.setRange(10, 600)
        self.duration.setSingleStep(10)
        self.duration.setValue(30)
        self.duration.setSuffix(" s")
        toolbar.addWidget(self.duration)
        leads_label = label("Derivações", "muted")
        self.capture_mode = QComboBox()
        self.capture_mode.addItem("DI", "di")
        self.capture_mode.addItem("6 derivações", "six")
        self.capture_mode.setCurrentIndex(1 if demo else 0)
        self.capture_mode.setAccessibleName("Derivações da nova captura")
        self.capture_mode.setToolTip("DI usa os dois eletrodos superiores. Selecione 6 derivações ao usar também o inferior.")
        leads_label.setBuddy(self.capture_mode)
        toolbar.addWidget(leads_label)
        toolbar.addWidget(self.capture_mode)
        toolbar.addStretch()
        self.open_button = QPushButton("Abrir captura")
        self.open_button.clicked.connect(self.open_recording)
        self.save_button = QPushButton("Salvar bruto")
        self.save_button.setToolTip("Salva as amostras originais, os dados da captura e as revisões de marcos e achados.")
        self.save_button.clicked.connect(self.save)
        self.pdf_button = QPushButton("Exportar PDF")
        self.pdf_button.clicked.connect(self.export_pdf)
        self.print_button = QPushButton("Imprimir")
        self.print_button.clicked.connect(self.print_report)
        for button in (self.open_button, self.save_button, self.pdf_button, self.print_button):
            toolbar.addWidget(button)
        outer.addLayout(toolbar)
        self.measure_panel=QWidget();panel=QVBoxLayout(self.measure_panel);panel.setContentsMargins(0,0,0,0);panel.setSpacing(6)
        self.analysis_summary=label('Análise automática · aguardando captura',wrap=True)
        self.analysis_summary.setStyleSheet('font-size:15px;font-weight:600');panel.addWidget(self.analysis_summary)
        self.analysis_context = label('', 'muted', True)
        self.analysis_context.setTextFormat(Qt.TextFormat.PlainText)
        self.analysis_context.hide();panel.addWidget(self.analysis_context)
        self.analysis_findings=label('',wrap=True);self.analysis_findings.hide();panel.addWidget(self.analysis_findings)
        self.analysis_pending=label('', 'muted', True);self.analysis_pending.hide();panel.addWidget(self.analysis_pending)
        self.analysis_quality=label('', 'muted', True);self.analysis_quality.setStyleSheet('color:#855b11;');self.analysis_quality.hide();panel.addWidget(self.analysis_quality)
        context_row = QHBoxLayout()
        patient_label = label('Paciente', 'muted')
        self.patient_name = QLineEdit()
        self.patient_name.setPlaceholderText('Nome opcional')
        self.patient_name.setAccessibleName('Nome do paciente (opcional)')
        self.patient_name.setMinimumWidth(150)
        patient_label.setBuddy(self.patient_name)
        self.patient_name.textEdited.connect(self.patient_name_changed)
        context_row.addWidget(patient_label)
        context_row.addWidget(self.patient_name, 1)
        context_row.addWidget(label('Idade','muted'))
        self.age=QSpinBox();self.age.setRange(-1,120);self.age.setSpecialValueText('Não informada');self.age.setValue(-1);self.age.setSuffix(' anos');self.age.setKeyboardTracking(False);context_row.addWidget(self.age)
        context_row.addWidget(label('Sexo de referência','muted'));self.sex=QComboBox()
        for text,value in [('Não informado',None),('Masculino','male'),('Feminino','female')]:self.sex.addItem(text,value)
        context_row.addWidget(self.sex)
        self.finding_button = QPushButton('Revisar achados…')
        self.finding_button.setToolTip('Ver cada marcação no traçado e confirmar ou descartar o diagnóstico proposto.')
        self.finding_button.clicked.connect(lambda: self.request_review('findings'))
        context_row.addWidget(self.finding_button)
        self.research_button=QPushButton('Detalhes da análise');self.research_button.clicked.connect(self.open_research);context_row.addWidget(self.research_button)
        panel.addLayout(context_row);outer.addWidget(self.measure_panel)
        self.age.valueChanged.connect(self.clinical_context_changed);self.sex.currentIndexChanged.connect(self.clinical_context_changed)

        body = QHBoxLayout()
        body.setSpacing(20)
        chart_column = QVBoxLayout()
        chart_top = QHBoxLayout()
        self.lead_title = label("AGUARDANDO CONTATOS", "section")
        chart_top.addWidget(self.lead_title)
        chart_top.addStretch()
        self.circle_beats = QCheckBox("Circular batimentos alterados")
        self.circle_beats.setToolTip("Marca o QRS de cada batimento identificado. Círculo contínuo para prematuro e tracejado para morfologia distinta.")
        chart_top.addWidget(self.circle_beats)
        self.beat_selector = QComboBox()
        self.beat_selector.setAccessibleName("Localizar batimento no traçado")
        self.beat_selector.setPlaceholderText("Localizar batimento")
        self.beat_selector.setToolTip("Ir ao batimento. A ordem é contada no trecho analisado e o tempo desde o início da captura.")
        self.beat_selector.activated.connect(self.locate_beat)
        self.beat_selector.hide()
        chart_top.addWidget(self.beat_selector)
        self.scale_label = label("25 mm/s  ·  10 mm/mV*", "muted")
        chart_top.addWidget(self.scale_label)
        chart_column.addLayout(chart_top)
        self.paper = ECGPaper()
        self.paper_scroll=QScrollArea();self.paper_scroll.setWidgetResizable(True);self.paper_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.paper_scroll.setWidget(self.paper);chart_column.addWidget(self.paper_scroll,1)
        self.paper_note = label("* Amplitude estimada. Grade calculada pelas dimensões físicas do monitor.", "muted", True)
        chart_column.addWidget(self.paper_note)
        playback = QHBoxLayout()
        self.play_button = QPushButton("Reproduzir")
        self.play_button.clicked.connect(self.replay)
        playback.addWidget(self.play_button)
        self.seek = QSlider(Qt.Orientation.Horizontal)
        self.seek.setRange(0, 1000)
        self.seek.sliderMoved.connect(self.scrub)
        playback.addWidget(self.seek, 1)
        self.position_label = label("00:00 / 00:00", "muted")
        playback.addWidget(self.position_label)
        chart_column.addLayout(playback)
        body.addLayout(chart_column, 1)

        side = QWidget()
        side.setObjectName('controls')
        side.setFixedWidth(244)
        sidebar = QVBoxLayout(side)
        sidebar.setContentsMargins(0, 0, 0, 0)
        sidebar.setSpacing(6)
        acquisition_row=QHBoxLayout();acquisition_row.setSpacing(8)
        self.state_label = label("Pronto para iniciar", "status", True)
        self.state_label.setStyleSheet('font-size:12px;')
        self.timer_label = label("00:00.0", "timer")
        acquisition_row.addWidget(self.timer_label);acquisition_row.addWidget(self.state_label,1);sidebar.addLayout(acquisition_row)
        self.state_label.setToolTip("Feche o Kardia no celular antes de iniciar a captura.")
        self.timer_label.setToolTip("Nenhuma amostra recebida")
        self.autorun=QCheckBox("Analisar ao concluir");self.autorun.setChecked(self.settings.value("research/autorun",True,type=bool));sidebar.addWidget(self.autorun)
        self.review_di_button = QPushButton("Revisar como DI")
        self.review_di_button.setCheckable(True)
        self.review_di_button.setToolTip("O traçado e a análise usam DI nesta sessão. O arquivo salvo mantém os dados originais.")
        self.review_di_button.toggled.connect(self.review_as_di)
        sidebar.addWidget(self.review_di_button)
        sidebar.addSpacing(2)
        rule = QFrame()
        rule.setObjectName("rule")
        sidebar.addWidget(rule)
        self.profile_combo=QComboBox()
        self.profile_combo.addItem("Pesquisa",EMPIRICAL)
        self.profile_combo.addItem("Referenciado",REFERENCED)
        self.profile_combo.setItemData(0,'Pesquisa · amplitudes estimadas em mV',Qt.ItemDataRole.ToolTipRole)
        self.profile_combo.setItemData(1,'Referência por canal',Qt.ItemDataRole.ToolTipRole)
        self.profile_combo.setToolTip('Pesquisa: amplitudes estimadas em mV. Referenciado: referências por canal em Detalhes da análise > Proveniência.')
        self.profile_combo.setCurrentIndex(max(0,self.profile_combo.findData(self.settings.value('research/profile',EMPIRICAL))))
        self.control_row(sidebar,'Processamento',self.profile_combo)
        self.auto = QCheckBox("Ajuste automático")
        self.auto.setChecked(True)
        self.auto.toggled.connect(self.auto_changed)
        sidebar.addWidget(self.auto)
        self.base = self.combo(sidebar, "Linha de base", [("Preservar", 0), ("0,05 Hz · leve", .05), ("0,5 Hz · padrão", .5), ("1 Hz · intensa", 1)], 2)
        self.smooth = self.combo(sidebar, "Suavização", [("Desligada", 0), ("25 Hz · intensa", 25), ("40 Hz · moderada", 40), ("80 Hz · leve", 80)], 1)
        self.notch = self.combo(sidebar, "Interferência", [("Desligada", 0), ("50 Hz", 50), ("60 Hz", 60)], 2)
        for combo in (self.base, self.smooth, self.notch):
            combo.currentIndexChanged.connect(self.manual_filter)
        self.raw_check = QCheckBox("Comparar com o bruto")
        self.raw_check.toggled.connect(self.raw_toggled)
        sidebar.addWidget(self.raw_check)
        self.raw_check.setToolTip("Filtros causais · buffer visual de 60 ms")
        self.speed = QComboBox()
        for value in (25, 50):
            self.speed.addItem(f"{value} mm/s", value)
        self.gain = QComboBox()
        for value in (5, 10, 20):
            self.gain.addItem(f"{value} mm/mV", value)
        self.gain.setCurrentIndex(1)
        self.speed.currentIndexChanged.connect(self.scales_changed)
        self.gain.currentIndexChanged.connect(self.scales_changed)
        self.control_row(sidebar,'Velocidade',self.speed)
        self.control_row(sidebar,'Ganho',self.gain)
        self.cal_button = QPushButton("Tela e calibração")
        self.cal_button.clicked.connect(self.calibrate)
        sidebar.addWidget(self.cal_button)
        sidebar.addStretch(1)
        side_scroll = QScrollArea()
        side_scroll.setFrameShape(QFrame.Shape.NoFrame)
        side_scroll.setWidgetResizable(True)
        side_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        side_scroll.setFixedWidth(260)
        side_scroll.setWidget(side)
        right=QWidget();right.setFixedWidth(260);right_column=QVBoxLayout(right);right_column.setContentsMargins(0,0,0,0);right_column.setSpacing(8)
        measure_heading = QHBoxLayout()
        measure_heading.addWidget(label('MEDIDAS', 'section'))
        measure_heading.addStretch()
        self.landmark_button = QPushButton('Revisar marcos…')
        self.landmark_button.setToolTip('Ajustar o início e o fim de P, QRS e T na mediana da captura.')
        self.landmark_button.clicked.connect(lambda: self.request_review('landmarks'))
        measure_heading.addWidget(self.landmark_button)
        right_column.addLayout(measure_heading)
        self.measure_table=QTableWidget(6,2);self.measure_table.setAccessibleName('Medidas do ECG')
        self.measure_table.horizontalHeader().hide();self.measure_table.verticalHeader().hide()
        self.measure_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.measure_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers);self.measure_table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.measure_table.setFocusPolicy(Qt.FocusPolicy.NoFocus);self.measure_table.setFrameShape(QFrame.Shape.NoFrame)
        self.measure_table.setStyleSheet('QTableWidget {background:white;gridline-color:#dfe7e3;}')
        self.measure_values={}
        for row,(key,title) in enumerate([('heart_rate','FC'),('pr','PR'),('qrs_duration','QRS'),('qt','QT'),('qtc_f','QTcF'),('p_duration','Duração de P')]):
            name=label(title);name.setContentsMargins(8,0,0,0);self.measure_table.setCellWidget(row,0,name)
            value=label('—');value.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter);value.setContentsMargins(0,0,8,0)
            value.setStyleSheet('font-size:14px;font-weight:600');self.measure_table.setCellWidget(row,1,value);self.measure_values[key]=value
            self.measure_table.setRowHeight(row,28)
        self.measure_table.setFixedHeight(170);right_column.addWidget(self.measure_table)
        self.qtc_unavailable=label('', 'muted', True);self.qtc_unavailable.hide();right_column.addWidget(self.qtc_unavailable)
        right_column.addWidget(side_scroll,1);body.addWidget(right)
        outer.addLayout(body, 1)
        self.footer = label("KardiaMobile 6L  /  M2 · 300 Hz nominais  /  Sem envio de dados", "muted")
        outer.addWidget(self.footer)
        self.tick_timer = QTimer(self)
        self.tick_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.tick_timer.timeout.connect(self.tick)
        self.tick_timer.start(16)
        for combo,key,default in ((self.base,'filters/baseline',.5),(self.smooth,'display/lowpass',25),(self.notch,'filters/notch',60),(self.speed,'display/speed',25),(self.gain,'display/gain',10)):
            combo.blockSignals(True);combo.setCurrentIndex(max(0,combo.findData(float(self.settings.value(key,default)))));combo.blockSignals(False)
        self.auto.blockSignals(True);self.auto.setChecked(self.settings.value('filters/auto',False,type=bool));self.auto.blockSignals(False)
        self.duration.setValue(int(self.settings.value('capture/duration',30)))
        self.raw_check.setChecked(self.settings.value('display/raw',False,type=bool))
        self.circle_beats.setChecked(self.settings.value('display/circle_beats',True,type=bool))
        self.paper.circle_beats = self.circle_beats.isChecked()
        self.circle_beats.toggled.connect(self.toggle_beat_circles)
        self._preferences_ready=True
        self.profile_combo.currentIndexChanged.connect(self.profile_changed)
        self.autorun.toggled.connect(self.autorun_changed)
        self.duration.valueChanged.connect(self.save_preferences)
        self.scales_changed();self.update_buttons()
        self.auto_changed(self.auto.isChecked())
        QTimer.singleShot(100, self.bind_screen)

    def combo(self, layout, title, items, index):
        combo = QComboBox()
        for text, data in items:
            combo.addItem(text, data)
        combo.setCurrentIndex(index)
        self.control_row(layout,title,combo)
        return combo

    def control_row(self, layout, title, combo):
        row=QHBoxLayout();row.setSpacing(6)
        caption=label(title);caption.setBuddy(combo);caption.setFixedWidth(94)
        combo.setAccessibleName(title);combo.setFixedWidth(144)
        row.addWidget(caption);row.addWidget(combo);layout.addLayout(row)

    def bind_screen(self):
        if self.windowHandle():
            self.windowHandle().screenChanged.connect(self.load_screen)
        self.load_screen()

    def load_screen(self, *_):
        screen = self.screen()
        key = screen_key(screen)
        self._screen_key = key
        self.paper.ppmx, self.paper.ppmy = screen_geometry(screen, self.settings)
        source = "ajustada com régua" if self.settings.value(f"screens/{key}/manual", False, type=bool) else "dimensões informadas pelo monitor"
        physical = screen.physicalSize()
        self.paper_note.setText(f"Grade física: {source} · amplitudes estimadas pelo perfil ativo.")
        self.paper.update()

    def set_state(self, text, detail=None):
        if self.state_label.text() != text and self.diagnostic:
            print(text, flush=True)
        self.state_label.setText(text)
        if detail is not None:
            self.state_label.setToolTip(detail)

    def auto_changed(self, checked):
        self.save_preferences()
        if not hasattr(self, "base"):
            return
        for combo in (self.base, self.smooth, self.notch):
            combo.setEnabled(not checked)
        if checked and self.recording and self.recording.n >= FS * 2:
            channels = 2 if self.recording.mode_at() == 6 else 1
            self.apply_filters(automatic_config(self.recording.raw[max(0, self.recording.n - 4 * FS):self.recording.n, :channels]))

    def manual_filter(self):
        if not self.auto.isChecked():
            self.apply_filters(FilterConfig(self.base.currentData(), self.smooth.currentData(), self.notch.currentData()))

    def apply_filters(self, config):
        for combo, value in ((self.base, config.baseline), (self.smooth, config.lowpass), (self.notch, config.notch)):
            combo.blockSignals(True)
            combo.setCurrentIndex(combo.findData(value))
            combo.blockSignals(False)
        self.paper.display_config=config
        if self.recording and self.recording.meta.get('end') is None and self.recording.config != config:
            self.recording.configure(config)
            self.dirty = True
        self.save_preferences()
        delay = Processor(config).delay_ms()
        self.raw_check.setToolTip(f"Filtro: ~{delay:.0f} ms a 10 Hz\nBuffer visual: 60 ms. Latência do aparelho não medida.")
        self.paper.update()

    def raw_toggled(self, checked):
        self.paper.raw_mode = checked
        self.save_preferences()
        self.paper.update()

    def scales_changed(self):
        self.save_preferences()
        self.paper.speed, self.paper.gain = self.speed.currentData(), self.gain.currentData()
        self.scale_label.setText(f"{self.paper.speed:g} mm/s  ·  {self.paper.gain:g} mm/mV*")
        self.paper.update()

    def protect_recording(self):
        if not self.dirty or not self.recording or not self.recording.n:
            return True
        choice = QMessageBox.question(self, "Preservar captura", "Salvar a captura antes de continuar?",
                                      QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
                                      QMessageBox.StandardButton.Save)
        if choice == QMessageBox.StandardButton.Cancel:
            return False
        if choice == QMessageBox.StandardButton.Save:
            return self.save()
        return True

    def start(self):
        if self.live or not self.protect_recording():
            return
        self.replaying = False
        self._analysis_timer.stop()
        if self._analysis_thread is not None and self._analysis_thread.isRunning():self._analysis_thread.requestInterruption()
        self.refresh_measure_panel()
        mode = self.capture_mode.currentData()
        self.recording = Recording(self.demo, acquisition_mode=mode)
        self.patient_name.clear()
        self.recorded_time.hide()
        self.recording.meta['clinical_context']=self.clinical_context()
        self.paper.analysis=None
        set_profile(self.recording,self.profile_combo.currentData())
        self.recording.meta["duration_requested"] = self.duration.value()
        self.recording.meta["mv_per_count"] = float(self.settings.value("amplitude/factor", MV_PER_COUNT))
        self.recording.meta["amplitude_verified"] = self.settings.value("amplitude/verified", False, type=bool)
        self.recording.configure(FilterConfig(self.base.currentData(), self.smooth.currentData(), self.notch.currentData()))
        self.paper.recording = self.recording
        self.paper.cursor = 0
        self.paper.overlay = "Aguardando o sinal"
        self.paper.overlay_detail = "O traçado aparece após a verificação inicial de contato e estabilidade."
        self.live = True
        self.dirty = False
        self.stable = 0
        self.second_stable = 0
        self.accepted_wall = None
        self.pending_finish = False
        self.stop_reason = ""
        self.demo_index = 0
        self.demo_clock = time.monotonic()
        self.last_auto = self.last_stats = 0
        self.timer_label.setText("00:00.0")
        placement = ("Toque os dois eletrodos superiores." if mode == 'di'
                     else "Toque os superiores e apoie o eletrodo inferior na perna esquerda.")
        self.set_state("Procurando o 6L", placement)
        self.paper.overlay_detail = placement
        if not self.demo:
            self.stream = Stream()
            self.stream.start()
        self.update_buttons()

    def accept_samples(self, arrived, samples):
        r = self.recording
        if not self.live or self.pending_finish:
            return
        old_n = r.n
        gap = r.last_arrival is not None and arrived - r.last_arrival > .12
        r.append(arrived, samples)
        self.dirty = True
        if gap:
            self.stable = 0
            self.second_stable = 0
        window = r.raw[max(0, r.n - FS):r.n]
        available = channel_available(r.raw[old_n:r.n])
        good = bool(available[:, 0].all()) and contact_ok(window[:, :1])
        second_good = not r.di_only and bool(available[:, 1].all()) and contact_ok(window[:, 1:])
        self.second_stable = self.second_stable + len(samples) if second_good and not gap else 0
        if self.second_stable < FS // 2:
            r.lead_modes[old_n:r.n] = np.minimum(r.lead_modes[old_n:r.n], 1)
        self.stable = self.stable + len(samples) if good and not gap else 0
        ready = r.n >= FS and self.stable >= FS // 2
        if r.di_only:
            description = "Captura em DI. Mantenha os dois contatos superiores."
        elif r.mode_at() == 6:
            description = "Seis derivações disponíveis. Mantenha os três contatos."
        else:
            description = "Somente DI disponível. Confira o contato inferior com a perna esquerda."
        if r.meta["start"] is None:
            self.set_state("Estabilizando o sinal", "Verificando contato e descartando o transiente inicial da exibição.")
            if ready:
                r.meta["start"] = float(r.times[old_n])
                r.meta['recorded_at'] = datetime.now().astimezone().isoformat(timespec='seconds')
                self.show_recorded_time()
                self.accepted_wall = time.monotonic()
                self.paper.overlay = ""
                self.set_state("Gravando", description)
        if r.meta["start"] is not None:
            r.quality[old_n:r.n] = ready
            if not ready:
                self.set_state("Ajuste o contato", "O trecho capturado será preservado. O intervalo ruim ficará marcado como lacuna.")
            else:
                self.set_state("Gravando", description)
        if self.auto.isChecked() and r.n >= FS * 2 and time.monotonic() - self.last_auto > 4:
            channels = 2 if r.mode_at() == 6 else 1
            self.apply_filters(automatic_config(r.raw[max(0, r.n - FS * 4):r.n, :channels]))
            self.last_auto = time.monotonic()

    def stop(self, reason="Interrompida pelo usuário"):
        if not self.live or self.pending_finish:
            return
        self.stop_reason = reason
        self.pending_finish = True
        self.stop_button.setEnabled(False)
        if self.stream and self.stream.thread.is_alive():
            self.stream.stop()
            self.set_state("Finalizando", "Desconectando e preservando os dados capturados.")
        else:
            self.finish()

    def finish(self):
        r = self.recording
        self.live = self.pending_finish = False
        if r and r.n:
            if self.stop_reason == "Duração programada concluída" and r.meta.get("start") is not None:
                end = float(r.meta["start"]) + r.meta["duration_requested"]
                r.n = int(np.searchsorted(r.times[:r.n], end, side="right"))
            r.meta["end"] = r.last_time
            r.meta["reason"] = self.stop_reason or "Conexão encerrada"
            self.paper.cursor = r.last_time
            if r.meta["start"] is not None:
                self.paper.overlay = ""
                self.set_state("Captura preservada", r.meta["reason"] + ". Salve o bruto para reproduzir depois.")
            else:
                self.paper.overlay = "Não houve trecho estável"
                self.paper.overlay_detail = "Os dados recebidos podem ser salvos para investigação."
                self.set_state("Sem trecho estável", self.stop_reason or "Confira os três contatos e tente novamente.")
        else:
            self.paper.overlay = "Nenhum sinal recebido"
            self.paper.overlay_detail = "Toque os eletrodos e clique em Iniciar para tentar novamente."
            self.set_state("Captura não iniciada", self.stop_reason or "6L não encontrado.")
        self.update_buttons()
        self.schedule_analysis()

    def tick(self):
        now = time.monotonic()
        if self.live and self.demo and not self.pending_finish:
            target = int((now - self.demo_clock) * FS)
            count = min(target - self.demo_index, 90)
            if count > 0:
                self.accept_samples(now, synthetic_pairs(self.demo_index, count))
                self.demo_index += count
        if self.stream:
            for _ in range(512):
                try:
                    kind, data = self.stream.events.get_nowait()
                except queue.Empty:
                    break
                if kind == "samples":
                    self.accept_samples(*data)
                elif kind == "status" and self.live and not self.pending_finish:
                    self.state_label.setToolTip(data)
                elif kind == "error" and self.live:
                    self.stop_reason = data
                    self.set_state('Falha na aquisição',data)
                elif kind == "done" and self.live:
                    self.finish()
            if self.stream.overflow and self.live:
                self.stop_reason = "Fluxo excedeu a capacidade de processamento"
                if not self.stream.thread.is_alive():
                    self.finish()
        r = self.recording
        if self.live and r and r.n:
            silence = now - r.last_arrival
            if silence > .5 and r.meta["start"] is not None and not self.pending_finish:
                self.set_state("Ajuste o contato", "Sem novas amostras. O cronômetro continua; os dados anteriores permanecem preservados.")
            if self.accepted_wall is not None:
                elapsed = now - self.accepted_wall
                self.timer_label.setText(self.clock(min(elapsed, self.duration.value()), True))
                self.paper.cursor = max(float(r.meta["start"]), r.last_time + min(silence, .2) - .06)
                if elapsed >= self.duration.value() and not self.pending_finish:
                    self.stop("Duração programada concluída")
            if now - self.last_stats >= 1:
                self.timer_label.setToolTip(f"{r.n:,} pares de amostras\n{r.gaps} interrupção(ões) de transporte")
                if self.diagnostic:
                    print(f"Amostras={r.n}; aceitas={int(r.quality[:r.n].sum())}; lacunas={r.gaps}; estado={self.state_label.text()}", flush=True)
                self.last_stats = now
        if self.replaying and r:
            self.paper.cursor = self.replay_offset + now - self.replay_clock
            if self.paper.cursor >= r.last_time:
                self.paper.cursor = r.last_time
                self.replaying = False
                self.play_button.setText("Reproduzir")
        if r and r.meta.get("start") is not None:
            mode = r.mode_at(self.paper.cursor)
            self.lead_title.setText("SEIS DERIVAÇÕES" if mode == 6 else "D1 · UMA DERIVAÇÃO" if mode == 1 else "AJUSTE OS CONTATOS SUPERIORES")
            begin = float(r.meta["start"])
            length = max(.001, r.last_time - begin)
            elapsed = max(0, self.paper.cursor - begin)
            if not self.seek.isSliderDown():
                self.seek.setValue(int(min(1, elapsed / length) * 1000))
            self.position_label.setText(f"{self.clock(elapsed)} / {self.clock(length)}")
        if self.screen() and self._screen_key and screen_key(self.screen()) != self._screen_key:
            self.load_screen()
        # Paused records do not need 60 identical paints per second. Explicit
        # changes to filters, scale, analysis or screen already call update().
        visual_state=(id(r),r.n if r else 0,self.paper.cursor,self.live)
        if visual_state!=getattr(self,'_last_visual_state',None):
            self._last_visual_state=visual_state
            self.paper.update()

    @staticmethod
    def clock(seconds, decimal=False):
        minutes, seconds = divmod(max(0, seconds), 60)
        return f"{int(minutes):02d}:{seconds:04.1f}" if decimal else f"{int(minutes):02d}:{int(seconds):02d}"

    def update_buttons(self):
        have = bool(self.recording and self.recording.n)
        stable = have and self.recording.meta.get("start") is not None
        self.start_button.setEnabled(not self.live)
        self.stop_button.setEnabled(self.live and not self.pending_finish)
        self.duration.setEnabled(not self.live)
        self.capture_mode.setEnabled(not self.live)
        self.open_button.setEnabled(not self.live)
        self.save_button.setEnabled(have and not self.live)
        self.research_button.setEnabled(stable and not self.live)
        can_open_editor = bool(stable and not self.live and self._requested_review is None)
        self.landmark_button.setEnabled(can_open_editor)
        self.finding_button.setEnabled(can_open_editor)
        self.age.setEnabled(not self.live);self.sex.setEnabled(not self.live)
        self.patient_name.setEnabled(self.recording is not None)
        self.pdf_button.setEnabled(stable and not self.live)
        self.print_button.setEnabled(stable and not self.live)
        self.play_button.setEnabled(stable and not self.live)
        self.seek.setEnabled(stable and not self.live)
        self.cal_button.setEnabled(not self.live)
        self.profile_combo.setEnabled(not self.live)
        r = self.recording
        can_review = bool(stable and not self.live and r.meta.get('end') is not None
                          and r.meta.get('acquisition_mode') != 'di' and np.any(r.lead_modes[:r.n] == 6))
        self.review_di_button.blockSignals(True)
        self.review_di_button.setChecked(bool(can_review and r.review_as_di))
        self.review_di_button.setVisible(can_review)
        self.review_di_button.setEnabled(can_review)
        self.review_di_button.blockSignals(False)

    def review_as_di(self, enabled):
        r = self.recording
        if r is None or self.live or r.meta.get('end') is None or enabled == r.review_as_di:
            return
        r.review_as_di = enabled
        self.paper.analysis = None
        self.paper.update()
        self.schedule_analysis(force=True)

    def replay(self):
        if not self.recording or self.live:
            return
        self.replaying = not self.replaying
        if self.replaying:
            start = float(self.recording.meta["start"])
            self.replay_offset = self.paper.cursor if self.paper.cursor < self.recording.last_time - .1 else start
            self.replay_clock = time.monotonic()
        self.play_button.setText("Pausar" if self.replaying else "Reproduzir")

    def scrub(self, value):
        r = self.recording
        if not r or r.meta.get("start") is None or self.live:
            return
        start = float(r.meta["start"])
        self.paper.cursor = start + (r.last_time - start) * value / 1000
        self.replay_offset, self.replay_clock = self.paper.cursor, time.monotonic()

    def save(self):
        if not self.recording or not self.recording.n:
            return False
        filename, _ = QFileDialog.getSaveFileName(self, "Salvar dados brutos", "captura.kardia", "Captura KardiaOS (*.kardia)")
        if not filename:
            return False
        try:
            save_recording(filename, self.recording)
            self.dirty = False
            self.set_state("Dados brutos salvos", "A captura inclui amostras originais, tempos, qualidade e parâmetros de processamento.")
            return True
        except Exception as exc:
            QMessageBox.warning(self, "Não foi possível salvar", str(exc))
            return False

    def open_recording(self):
        if not self.protect_recording():
            return
        filename, _ = QFileDialog.getOpenFileName(self, "Abrir dados brutos", "", "Captura KardiaOS (*.kardia)")
        if not filename:
            return
        try:
            recording = load_recording(filename)
            self.recording = recording
            stored=recording.meta.get('operational_profile')
            identifier=stored['id'] if stored else self.profile_combo.currentData()
            set_profile(recording,identifier)
            self.profile_combo.blockSignals(True);self.profile_combo.setCurrentIndex(self.profile_combo.findData(identifier));self.profile_combo.blockSignals(False)
            if not stored and identifier==EMPIRICAL:recording.configure(FilterConfig(self.base.currentData(),self.smooth.currentData(),self.notch.currentData()))
            self.paper.recording = recording
            self.paper.cursor = recording.last_time
            self.paper.overlay = "" if recording.meta.get("start") is not None else "Captura sem trecho estabilizado"
            self.apply_filters(FilterConfig(self.base.currentData(),self.smooth.currentData(),self.notch.currentData()))
            self.patient_name.setText(recording.patient_name)
            self.patient_name.setCursorPosition(0)
            self.show_recorded_time()
            self.sync_clinical_context();self.refresh_measure_panel()
            self.dirty = False
            self.replaying = False
            self.set_state("Captura carregada", "Dados sintéticos." if recording.meta.get("synthetic") else "Reprodução local. Você pode ajustar os filtros sem alterar o bruto.")
            self.timer_label.setToolTip(f"{recording.n:,} pares de amostras\n{recording.gaps} interrupção(ões)")
            self.timer_label.setText(self.clock(recording.last_time - float(recording.meta.get("start") or 0), True))
            self.update_buttons()
            self.schedule_analysis()
        except Exception as exc:
            QMessageBox.warning(self, "Captura inválida", str(exc))

    def show_recorded_time(self):
        timestamp = self.recording.recorded_time_text
        self.recorded_time.setText(f'Gravado em {timestamp}' if timestamp else '')
        self.recorded_time.setVisible(bool(timestamp))

    def patient_name_changed(self, text):
        name = text.strip()
        recording = self.recording
        if recording is None or name == recording.patient_name:
            return
        if name:
            recording.meta['patient_name'] = name
        else:
            recording.meta.pop('patient_name', None)
        self.dirty = True

    def clinical_context(self):
        return dict(age_years=self.age.value() if self.age.value()>=0 else None,sex=self.sex.currentData())

    def sync_clinical_context(self):
        from .rule_analysis import context
        values=context(self.recording)
        self.age.blockSignals(True);self.sex.blockSignals(True)
        self.age.setValue(int(values['age_years']) if values['age_years'] is not None else -1)
        self.sex.setCurrentIndex(max(0,self.sex.findData(values['sex'])))
        self.age.blockSignals(False);self.sex.blockSignals(False)

    def clinical_context_changed(self,*_):
        if self.recording is None:return
        self.recording.meta['clinical_context']=self.clinical_context();self.dirty=True
        self.schedule_analysis(force=True)

    def refresh_measure_panel(self,result=None):
        if result is None:
            self._requested_review = None
            self.update_buttons()
        classification=(result or {}).get('classification',{})
        self.analysis_summary.setText(classification.get('summary') or (result or {}).get('reason') or ('Análise automática indisponível; consulte os detalhes.' if result else 'Análise automática · aguardando captura'))
        review = (result or {}).get('measurements', {}).get('landmark_review', {})
        if review.get('origin') == 'manual':
            self.analysis_summary.setText(self.analysis_summary.text()+' · Marcos revisados manualmente')
        from .analysis_presentation import conclusion_details, pending_messages
        context = '\n'.join(filter(None, (*conclusion_details(result or {}), review_summary(result))))
        self.analysis_context.setText(context)
        self.analysis_context.setVisible(bool(context))
        findings = []
        for item in classification.get('findings', []):
            if classification.get('sinus_supported') and item['id'] in ('irregular', 'premature'):
                if item.get('interpretation'):
                    findings.append(item['interpretation'])
                continue
            findings.append(item['label'])
        self.analysis_findings.setText('; '.join(findings[:2])+(f'; mais {len(findings)-2} nos detalhes.' if len(findings)>2 else ''))
        self.analysis_findings.setVisible(bool(findings))
        pending=pending_messages(classification,compact=True)
        text='Pendências: '+' '.join(pending[:2])+ (f' Mais {len(pending)-2} nos detalhes.' if len(pending)>2 else '') if pending else ''
        self.analysis_pending.setText(text);self.analysis_pending.setToolTip('\n'.join(pending));self.analysis_pending.setVisible(bool(text))
        metrics=(result or {}).get('measurements',{}).get('metrics',{})
        from .measurement_quality import alerts
        messages=alerts((result or {}).get('measurements',{}))
        self.analysis_quality.setText('Revisar: '+'; '.join(messages[:2])+(' · demais alertas nos detalhes.' if len(messages)>2 else '') if messages else '')
        self.analysis_quality.setToolTip('\n'.join(messages));self.analysis_quality.setVisible(bool(messages))
        for key,widget in self.measure_values.items():
            metric=metrics.get(key,{});value=metric.get('value')
            widget.setText(f"{value:g} {metric.get('unit','')}" if value is not None else '—')
            from .measurement_quality import warning,detail
            alert=warning(metric)
            if alert:widget.setText(widget.text()+' *')
            widget.setToolTip(metric.get('reason') or detail(metric))
            widget.setStyleSheet('font-size:14px;font-weight:600;'+('color:#855b11;' if alert else ''))
        qtc=metrics.get('qtc_f',{})
        reason=qtc.get('reason','') if qtc.get('value') is None else ''
        self.qtc_unavailable.setText('QTcF indisponível: '+reason if reason else '')
        self.qtc_unavailable.setVisible(bool(reason))
        window=(result or {}).get('report_window')
        self.measure_panel.setToolTip(f"Trecho do laudo: {window['offset_seconds']:g}–{window['offset_seconds']+window['duration_seconds']:g} s." if window else '')
        self.beat_selector.clear()
        r = self.recording
        if r is not None and result and result.get('source_key') == analysis_key(r):
            for beat in marked_beats(result):
                if 0 <= beat.sample < r.n:
                    seconds = f"{r.times[beat.sample]-r.meta['start']:.2f}".replace('.', ',')
                    order = f'{beat.ordinal}º · ' if beat.ordinal is not None else ''
                    self.beat_selector.addItem(f'{order}{seconds} s · {BEAT_LABELS[beat.kind]}', beat.sample)
        self.beat_selector.setCurrentIndex(-1)
        self.beat_selector.setVisible(self.circle_beats.isChecked() and self.beat_selector.count() > 0)

    def toggle_beat_circles(self, checked):
        self.paper.circle_beats = checked
        self.beat_selector.setVisible(checked and self.beat_selector.count() > 0)
        self.paper.update()
        self.save_preferences()

    def locate_beat(self, index):
        sample = self.beat_selector.itemData(index)
        if sample is None or not self.paper.current_analysis():
            return
        self.replaying = False
        self.play_button.setText("Reproduzir")
        self.paper.center_sample(sample)
        self.tick()

    def save_preferences(self,*_):
        if not self._preferences_ready or self.demo:return
        for key,value in [('research/profile',self.profile_combo.currentData()),('research/autorun',self.autorun.isChecked()),
            ('filters/auto',self.auto.isChecked()),('filters/baseline',self.base.currentData()),('display/lowpass',self.smooth.currentData()),('filters/notch',self.notch.currentData()),
            ('display/speed',self.speed.currentData()),('display/gain',self.gain.currentData()),('display/raw',self.raw_check.isChecked()),
            ('display/circle_beats',self.circle_beats.isChecked()),('capture/duration',self.duration.value())]:self.settings.setValue(key,value)

    def profile_changed(self,*_):
        self.save_preferences()
        if self.recording is not None:
            set_profile(self.recording,self.profile_combo.currentData());self.dirty=True;self.paper.update();self.schedule_analysis(force=True)

    def autorun_changed(self,*_):
        self.save_preferences()
        if not self.autorun.isChecked():
            self._analysis_timer.stop();self._analysis_pending=False
            self._requested_review = None
            self.update_buttons()
            if self._analysis_thread is not None and self._analysis_thread.isRunning():self._analysis_thread.requestInterruption()
        else:self.schedule_analysis()

    def schedule_analysis(self,force=False):
        if self.live or not force and not self.autorun.isChecked():return
        if self.recording is None or self.recording.meta.get('start') is None:return
        self.paper.analysis=None;self.paper.update();self.refresh_measure_panel()
        self.analysis_summary.setText('Preparando análise local.');self.analysis_summary.show();self._analysis_timer.start()

    def start_background_analysis(self):
        if self.live or self.recording is None or self._closing_analysis:return
        if self._analysis_thread is not None and self._analysis_thread.isRunning():
            self._analysis_pending=True;self._analysis_thread.requestInterruption();return
        self._analysis_pending=False;r=self.recording
        previous=cached_analysis(r)
        if previous:self.background_result(r,previous);return
        from .analysis_dialog import AutomaticThread
        self._analysis_thread=AutomaticThread(r,self)
        self._analysis_thread.result_ready.connect(lambda value,record=r:self.background_result(record,value))
        self._analysis_thread.finished.connect(self.background_finished)
        self.analysis_summary.setText('Analisando o registro em segundo plano…');self.analysis_summary.show();self._analysis_thread.start()

    def background_result(self,record,result):
        if self.recording is not record:return
        if result.get('source_key') and result['source_key'] != analysis_key(record):return
        if cache_analysis(record,result):
            self.paper.analysis=result;self.paper.update()
            self.refresh_measure_panel(result)
            self.raw_check.setToolTip('Revisão: filtros de fase zero.\nAo vivo: filtros causais e buffer de 60 ms.')
        elif result.get('status')=='cancelled':self.analysis_summary.setText('Análise interrompida.')
        else:self.analysis_summary.setText(result.get('reason','Processamento alterado; reavaliando o registro.'))
        if self._requested_review is not None and self._requested_review[0] == result.get('source_key'):
            if result.get('status') == 'cancelled' and self._analysis_pending:
                return
            _, kind = self._requested_review
            self._requested_review = None
            self.update_buttons()
            QTimer.singleShot(0, self, lambda: self.show_review(record, result, kind))

    def background_finished(self):
        if self._closing_analysis:self.close()
        elif self._analysis_pending:self._analysis_timer.start()

    def open_research(self):
        if self.live:
            return
        from .analysis_dialog import AutomaticAnalysisDialog
        AutomaticAnalysisDialog(self.recording, self).exec()

    def request_review(self, kind):
        record = self.recording
        if self.live or record is None or record.meta.get('start') is None or self._requested_review is not None:
            return
        result = cached_analysis(record)
        if result is not None:
            self.show_review(record, result, kind)
            return
        # Reuse any in-flight analysis of this capture, including a manual request with autorun off.
        key = analysis_key(record)
        self._requested_review = (key, kind)
        self.update_buttons()
        self._analysis_timer.stop()
        job = self._analysis_thread
        if job and job.isRunning() and job.request_key == key and not job.isInterruptionRequested():
            return
        self.start_background_analysis()

    def show_review(self, record, result, kind):
        if (self._closing_analysis or not self.isVisible() or self.live or record is not self.recording
                or result.get('source_key') != analysis_key(record)):
            return
        if kind == 'findings':
            if result.get('status') != 'completed' or not review_of(result).get('items'):
                self.statusBar().showMessage(result.get('reason') or 'Nenhum achado circulado para revisar nesta captura.', 8000)
                return
            from .finding_editor import review_findings as edit
            title = 'Revisão dos achados'
        else:
            if (result.get('status') != 'completed' or not result.get('representative')
                    or not result.get('measurements', {}).get('landmark_review')):
                self.statusBar().showMessage(result.get('reason') or 'A captura não forneceu uma mediana para revisar.', 8000)
                return
            from .landmark_editor import review_landmarks as edit
            title = 'Revisão dos marcos'
        try:
            if not edit(record, result, self, self.paper):
                return
        except ValueError as exc:
            QMessageBox.warning(self, title, str(exc))
        else:
            self.dirty = True
            self.statusBar().showMessage('Revisão aplicada. Use Salvar bruto para gravá-la na captura.', 8000)
        self.schedule_analysis(force=True)

    def report(self):
        analysis = cached_analysis(self.recording) if self.recording is not None else None
        if analysis is None and self.recording is not None and self.recording.meta.get('end') is not None:
            from .automatic_analysis import automatic_analysis
            analysis = automatic_analysis(self.recording)
            cache_analysis(self.recording, analysis)
        return pdf_bytes(self.recording, self.speed.currentData(), self.gain.currentData(),
                         self.raw_check.isChecked(), analysis=analysis, circle_beats=self.circle_beats.isChecked())

    def export_pdf(self):
        filename,_=QFileDialog.getSaveFileName(self,'Exportar PDF','ecg.pdf','PDF (*.pdf)')
        if not filename:return
        try:
            Path(filename).write_bytes(self.report())
            self.statusBar().showMessage('PDF exportado.',5000)
        except (OSError,ValueError,RuntimeError) as exc:
            QMessageBox.warning(self,'Falha na exportação',str(exc))

    def print_report(self):
        from .preview import PrintPreview
        try:
            preview = PrintPreview(self.recording, self.speed.currentData(),
                                   self.gain.currentData(), self.raw_check.isChecked(), self,
                                   circle_beats=self.circle_beats.isChecked())
            preview.exec()
        except Exception as exc:
            QMessageBox.warning(self, "Falha na prévia", str(exc))

    def calibrate(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Tela e calibração")
        layout = QVBoxLayout(dialog)
        layout.addWidget(label("Escala física do monitor", "brand"))
        screen = self.screen()
        physical = screen.physicalSize()
        layout.addWidget(label(f"{screen.name()} · {physical.width():.0f} × {physical.height():.0f} mm informados pelo monitor.\nA grade usa essas dimensões e acompanha o monitor ao mover a janela.", "muted", True))
        layout.addWidget(Ruler(self.paper.ppmx, self.paper.ppmy))
        form = QFormLayout()
        horizontal, vertical = QDoubleSpinBox(), QDoubleSpinBox()
        for spin, value in ((horizontal, 100), (vertical, 50)):
            spin.setRange(10, 250)
            spin.setDecimals(1)
            spin.setValue(value)
            spin.setSuffix(" mm")
        form.addRow("Horizontal medido com régua", horizontal)
        form.addRow("Vertical medido com régua", vertical)
        manual = QCheckBox("Aplicar medidas conferidas com régua")
        form.addRow(manual)
        factor = QDoubleSpinBox()
        factor.setDecimals(9)
        factor.setRange(.00000001, .1)
        factor.setSingleStep(.000001)
        factor.setValue(float(self.settings.value("amplitude/factor", MV_PER_COUNT)))
        verified = QCheckBox("Declaracao legada de amplitude; referencia por canal em Analise > Referencia")
        verified.setChecked(self.settings.value("amplitude/verified", False, type=bool))
        form.addRow("mV por contagem digital", factor)
        form.addRow(verified)
        layout.addLayout(form)
        layout.addWidget(label("O valor inicial de amplitude é uma inferência das especificações do 6L. Não equivale a calibração. A polaridade também requer validação externa.", "muted", True))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            if manual.isChecked():
                self.settings.setValue(f"screens/{self._screen_key}/x", self.paper.ppmx * 100 / horizontal.value())
                self.settings.setValue(f"screens/{self._screen_key}/y", self.paper.ppmy * 50 / vertical.value())
                self.settings.setValue(f"screens/{self._screen_key}/manual", True)
            self.settings.setValue("amplitude/factor", factor.value())
            self.settings.setValue("amplitude/verified", verified.isChecked())
            if self.recording:
                self.recording.meta.update(mv_per_count=factor.value(), amplitude_verified=verified.isChecked())
                self.dirty = True
                self.schedule_analysis(force=True)
            self.load_screen()

    def closeEvent(self, event):
        self._analysis_timer.stop()
        if self._requested_review is not None:
            self._requested_review = None
            self.update_buttons()
        if not self.live and self._analysis_thread is not None and self._analysis_thread.isRunning():
            self._closing_analysis=True;self._analysis_thread.requestInterruption();event.ignore();return
        if self.live:
            self.stop("Janela encerrada pelo usuário")
            event.ignore()
            self.set_state("Finalizando", "Aguarde desconectar e feche a janela novamente para salvar ou descartar.")
        elif self.protect_recording():
            event.accept()
        else:
            self._closing_analysis=False
            event.ignore()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--start", action="store_true")
    parser.add_argument("--diagnostic", action="store_true")
    parser.add_argument("--validation-output", help=argparse.SUPPRESS)
    parser.add_argument("--automatic-smoke-test", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--research-smoke-test", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--smoke-test", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if sys.stdout is not None and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    app = QApplication(sys.argv[:1])
    app.setApplicationName("KardiaOS")
    app.setFont(QFont("Segoe UI", 10))
    app.setStyleSheet(STYLE)
    if args.smoke_test or args.research_smoke_test or args.automatic_smoke_test:
        import json
        from . import __version__
        try:
            from .smoke import check, check_research, check_automatic
            selected = check_automatic if args.automatic_smoke_test else check_research if args.research_smoke_test else check
            details = selected() or {}
            outcome = dict(status="passed", version=__version__, synthetic_only=True, **details)
        except Exception as exc:
            outcome = dict(status="failed", version=__version__, error=type(exc).__name__ + ": " + str(exc), synthetic_only=True)
        # Offscreen smoke jobs do not enter app.exec(); dispose their widgets
        # while QApplication still owns the Qt runtime, including deferred objects.
        from PySide6.QtCore import QCoreApplication,QEvent
        app.processEvents()
        for widget in app.topLevelWidgets():widget.deleteLater()
        QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
        app.processEvents()
        if args.validation_output:
            Path(args.validation_output).write_text(json.dumps(outcome, ensure_ascii=False, indent=2), encoding="utf-8")
        sys.exit(0 if outcome["status"] == "passed" else 1)
    window = Window(args.demo, args.diagnostic)
    window.show()
    if args.start:
        QTimer.singleShot(500, window.start)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
