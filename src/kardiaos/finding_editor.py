"""Step through proposed findings on the original trace before reporting them."""
from PySide6.QtWidgets import (QComboBox, QDialog, QFrame, QHBoxLayout, QLabel, QMenu,
                               QPushButton, QScrollArea, QVBoxLayout)

from .finding_review import proposal_text, review_of, save_decisions
from .paper import ECGPaper
from .timing_markers import MarkedBeat


class FindingEditor(QDialog):
    def __init__(self, recording, analysis, parent=None, paper=None):
        super().__init__(parent)
        self.setWindowTitle('Revisar achados')
        self.resize(920, 560)
        self.setMinimumSize(680, 440)
        self.recording = recording
        self.items = review_of(analysis)['items']
        self.original = {v['sample']: v['decision'] for v in self.items if v['decision']}
        self.decisions = dict(self.original)
        self.index = next((i for i, v in enumerate(self.items) if not v['decision']), 0)

        box = QVBoxLayout(self)
        box.setContentsMargins(18, 16, 18, 16)
        top = QHBoxLayout()
        self.position = QLabel()
        self.position.setStyleSheet('font-size:16px; font-weight:600;')
        top.addWidget(self.position)
        top.addStretch()
        self.previous = QPushButton('Anterior')
        self.next = QPushButton('Próximo')
        self.previous.clicked.connect(lambda: self.show_item(self.index-1))
        self.next.clicked.connect(lambda: self.show_item(self.index+1))
        top.addWidget(self.previous)
        top.addWidget(self.next)
        box.addLayout(top)
        self.proposal = QLabel()
        self.proposal.setWordWrap(True)
        box.addWidget(self.proposal)

        line = QHBoxLayout()
        self.status = QLabel()
        self.status.setObjectName('muted')
        line.addWidget(self.status)
        line.addStretch()
        scale = QLabel()
        scale.setObjectName('muted')
        line.addWidget(scale)
        self.lead = QComboBox()
        self.lead.setAccessibleName('Derivação do achado')
        for name in analysis['measurements']['alignment']['channels']:
            self.lead.addItem('D'+name if name in ('I', 'II', 'III') else name)
        if self.lead.count() > 1:
            line.addWidget(QLabel('Derivação'))
            line.addWidget(self.lead)
        else:
            self.lead.setParent(self)
            self.lead.hide()
        box.addLayout(line)
        self.trace = ECGPaper()
        self.trace.recording = recording
        self.trace.overlay = ''
        self.trace.setMinimumSize(360, 180)
        if paper is not None:
            self.trace.ppmx, self.trace.ppmy = paper.ppmx, paper.ppmy
            self.trace.speed, self.trace.gain = paper.speed, paper.gain
            self.trace.raw_mode, self.trace.display_config = paper.raw_mode, paper.display_config
        scale.setText(f'{self.trace.speed:g} mm/s · {self.trace.gain:g} mm/mV')
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.trace)
        box.addWidget(scroll, 1)
        self.lead.currentIndexChanged.connect(self.select_lead)

        choices = QHBoxLayout()
        self.confirm = QPushButton('Confirmar achado')
        self.confirm.clicked.connect(lambda: self.decide('confirmed'))
        choices.addWidget(self.confirm)
        self.discard = QPushButton('Descartar…')
        menu = QMenu(self.discard)
        self.keep_qrs = menu.addAction('Descartar o achado e manter o QRS')
        self.artifact = menu.addAction('Onda T ou artefato · excluir a marcação dos RR')
        self.keep_qrs.triggered.connect(lambda: self.decide('dismissed'))
        self.artifact.triggered.connect(lambda: self.decide('artifact'))
        self.discard.setMenu(menu)
        choices.addWidget(self.discard)
        self.reset = QPushButton('Voltar a pendente')
        self.reset.clicked.connect(lambda: self.decide(None))
        choices.addWidget(self.reset)
        choices.addStretch()
        box.addLayout(choices)

        bottom = QHBoxLayout()
        self.progress = QLabel()
        bottom.addWidget(self.progress)
        bottom.addStretch()
        cancel = QPushButton('Cancelar')
        cancel.clicked.connect(self.reject)
        bottom.addWidget(cancel)
        self.apply = QPushButton('Aplicar ao laudo')
        self.apply.setObjectName('primary')
        self.apply.clicked.connect(self.accept)
        bottom.addWidget(self.apply)
        box.addLayout(bottom)
        self.show_item(self.index)

    def select_lead(self, index):
        self.trace.focus_lead = index
        self.trace.update()

    def show_item(self, index):
        self.index = index
        item = self.items[index]
        sample = item['sample']
        total = len(self.items)
        self.position.setText(f'Achado {index+1} de {total}')
        seconds = f"{self.recording.times[sample]-self.recording.meta['start']:.2f}".replace('.', ',')
        self.proposal.setText('Diagnóstico proposto: '+proposal_text(item))
        decision = self.decisions.get(sample)
        label = {None: 'Pendente', 'confirmed': 'Confirmado', 'dismissed': 'Descartado · QRS mantido',
                 'artifact': 'Descartado · onda T ou artefato'}[decision]
        if decision is None and item.get('proposal_changed'):
            label += ' · proposta alterada após o recálculo'
        self.status.setText(f'{seconds} s desde o início · {label}')
        self.trace.focus_beat = MarkedBeat(sample, item['kind'], item['ordinal'])
        self.trace.center_sample(sample)
        self.previous.setEnabled(index > 0)
        self.next.setEnabled(index+1 < total)
        self.reset.setEnabled(decision is not None)
        self.apply.setEnabled(self.decisions != self.original)
        self.progress.setText(f'Revisados: {len(self.decisions)} de {total}')

    def decide(self, decision):
        sample = self.items[self.index]['sample']
        if decision is None:
            self.decisions.pop(sample, None)
        else:
            self.decisions[sample] = decision
        self.show_item(min(self.index+1, len(self.items)-1) if decision else self.index)


def review_findings(recording, analysis, parent, paper):
    editor = FindingEditor(recording, analysis, parent, paper)
    try:
        return editor.exec() == QDialog.DialogCode.Accepted and save_decisions(recording, analysis, editor.decisions)
    finally:
        editor.deleteLater()
