"""Scelta di formato, qualità e intervallo di esportazione."""
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QFormLayout, QComboBox, QDialogButtonBox,
                              QLabel, QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox, QPushButton)
from PySide6.QtCore import Qt
from media import RATES, BITRATES


class ExportDialog(QDialog):
    def __init__(self, editor):
        super().__init__(editor)
        self.setWindowTitle("Esporta • Litti Garage Studio")
        self.setMinimumWidth(440)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(23,22,23,22)
        layout.setSpacing(18)
        title = QLabel("Esporta audio o MIDI")
        title.setObjectName("brand")
        layout.addWidget(title)
        form = QFormLayout()
        form.setSpacing(12)
        layout.addLayout(form)

        def choice(label, options):
            box = QComboBox()
            for name, value in options:
                box.addItem(name, value)
            form.addRow(label,box)
            return box

        self.scope = choice("Contenuto", [("Mix completo",0),("Tutte le tracce in file separati",-1)] +
                            [(f"{i:02}   {g[0].name}",i) for i,g in enumerate(editor.project.lanes(),1)])
        self.format = choice("Formato", [(f.upper(), f) for f in ("wav","mp3","aiff","flac","mid")])
        self.quality = choice("Qualità",[])
        self.rate = choice("Campionamento",[])
        self.format.currentIndexChanged.connect(self.update_options)
        self.update_options()
        note = QLabel("Gli stem partono da zero, compresi i silenzi. Il MIDI conserva le note delle parti strumentali.")
        note.setWordWrap(True)
        layout.addWidget(note)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Scegli destinazione")
        buttons.button(QDialogButtonBox.Cancel).setText("Annulla")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def update_options(self):
        fmt = self.format.currentData()
        self.quality.clear()
        self.rate.clear()
        for rate in RATES[:2] if fmt=="mp3" else RATES:
            self.rate.addItem(f"{rate} Hz",rate)
        if fmt=="mp3":
            for value in BITRATES:
                self.quality.addItem(f"{value} kb/s",value)
            self.quality.setCurrentIndex(3)
        elif fmt=="mid":
            self.quality.addItem("MIDI tipo 1",24)
            self.rate.clear()
            self.rate.addItem("960 tick per quarto",44100)
        else:
            for bits in (16,24):
                self.quality.addItem(f"PCM {bits} bit",bits)
            if fmt!="flac":
                self.quality.addItem("Float 32 bit",32)
            self.quality.setCurrentIndex(1)
        self.quality.setEnabled(fmt!="mid")
        self.rate.setEnabled(fmt!="mid")

    def options(self):
        key = "bitrate" if self.format.currentData()=="mp3" else "bits"
        return {"rate":self.rate.currentData(),key:self.quality.currentData()}


class NotesDialog(QDialog):
    fields = ("tick","length","pitch","velocity")

    def __init__(self, editor):
        super().__init__(editor)
        self.setWindowTitle("Note MIDI della regione")
        self.resize(690,480)
        self.editor = editor
        self.number = editor.view.index+1
        self.notes = editor.project.notes(self.number)
        layout = QVBoxLayout(self)
        title = QLabel(editor.project.tracks[self.number-1].name)
        title.setObjectName("brand")
        layout.addWidget(title)
        layout.addWidget(QLabel("Posizioni relative all’inizio della regione. Un quarto corrisponde a 960 tick."))
        self.table = QTableWidget(len(self.notes),5)
        self.table.setHorizontalHeaderLabels(["Inizio (tick)","Durata (tick)","Nota 0–127","Intensità 1–127","Elimina"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setStyleSheet("QTableWidget {gridline-color:#334052;selection-background-color:#246657;}"
                                 "QHeaderView::section {background:#263442;padding:6px;border:0;}")
        for i,note in enumerate(self.notes):
            for j,value in enumerate(note):
                self.table.setItem(i,j,QTableWidgetItem(str(value)))
            delete = QTableWidgetItem()
            delete.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
            delete.setCheckState(Qt.Unchecked)
            self.table.setItem(i,4,delete)
        layout.addWidget(self.table)
        add = QPushButton("+  Aggiungi nota")
        add.clicked.connect(self.add_note)
        layout.addWidget(add)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Applica")
        buttons.button(QDialogButtonBox.Cancel).setText("Annulla")
        buttons.accepted.connect(self.apply)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def add_note(self):
        i = self.table.rowCount()
        self.table.insertRow(i)
        for j in range(4):
            self.table.setItem(i,j,QTableWidgetItem(""))
        delete = QTableWidgetItem()
        delete.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
        delete.setCheckState(Qt.Unchecked)
        self.table.setItem(i,4,delete)
        self.table.setCurrentCell(i,0)
        self.table.scrollToBottom()

    def apply(self):
        try:
            edits = {}
            additions = []
            for i in range(self.table.rowCount()):
                if self.table.item(i,4).checkState()==Qt.Checked:
                    if i<len(self.notes):
                        edits[i+1] = None
                    continue
                try:
                    updated = tuple(int(self.table.item(i,j).text()) for j in range(4))
                except ValueError:
                    raise ValueError(f"Completa i quattro valori numerici alla riga {i+1}") from None
                if i>=len(self.notes):
                    additions.append(updated)
                elif updated!=self.notes[i]:
                    edits[i+1] = dict(zip(self.fields,updated))
            if edits or additions:
                self.editor.checkpoint("Modifica note MIDI")
                try:
                    self.editor.project.change_notes(self.number,edits,additions)
                except Exception:
                    self.editor.undo_stack.pop()
                    raise
                self.editor.view.peaks.append(None)
                self.editor.changed()
            self.accept()
        except Exception as exc:
            QMessageBox.warning(self,"Note MIDI",str(exc))
