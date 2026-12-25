"""Creazione tracce e registrazione da dispositivi locali."""
from pathlib import Path
from PySide6.QtCore import Qt, QTimer, QStandardPaths
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QPushButton,QLineEdit,
                               QLabel,QComboBox,QSpinBox,QCheckBox,QFileDialog,QProgressBar,QMessageBox)
from studio import Session, RATE
from timeline import clock
from recording import Capture, inputs

KINDS = {"mono":"Audio mono","stereo":"Audio stereo","midi":"Strumento MIDI","drums":"Batteria MIDI"}
STYLE = """
QPushButton#red {background:#d94252; color:white; border:1px solid #fe6571;}
QPushButton#red:hover {background:#eb5262;}
QPushButton#red:disabled {background:#4a323c; color:#b79ea4; border-color:#694452;}
QSpinBox {background:#101721; border:1px solid #374454; padding:6px; border-radius:5px;}
QLabel#hint {color:#b4c6da;}
"""


class TrackPanel(QDialog):
    def __init__(self,editor,mode="new"):
        super().__init__(editor)
        self.editor = editor
        self.project = editor.project or Session()
        self.frame = editor.position if editor.project else 0
        self.mode = mode
        self.capture = self.result_index = None
        self.track = editor.selected_track() if editor.project else None
        self.base = self.project.tracks[editor.view.index] if self.track else None
        self.initial = self.project.track_type(self.base) if self.base else "mono"
        self.devices = []
        self.setMinimumWidth(560)
        self.setStyleSheet(STYLE)
        title = {"new":"Nuova traccia","type":"Tipo di traccia","record":"Registra"}[mode]
        self.setWindowTitle(title+" • Litti Garage Studio")
        body = QVBoxLayout(self)
        body.setContentsMargins(20,18,20,16)
        body.setSpacing(14)
        top = QHBoxLayout()
        body.addLayout(top)
        heading = QLabel(title)
        heading.setObjectName("brand")
        top.addWidget(heading)
        top.addStretch()
        self.time = QLabel(clock(self.frame))
        self.time.setObjectName("clock")
        top.addWidget(self.time)
        self.form = QFormLayout()
        self.form.setSpacing(10)
        body.addLayout(self.form)
        self.kind = QComboBox()
        for key,label in KINDS.items():
            if mode!="type" or (key in ("mono","stereo"))==(self.initial in ("mono","stereo")):
                self.kind.addItem(label,key)
        if mode!="new" and not (mode=="record" and self.initial in ("midi","drums") and not self.base.empty):
            self.kind.setCurrentIndex(self.kind.findData(self.initial))
        self.form.addRow("Tipo",self.kind)
        self.name = QLineEdit()
        self.name.setMaxLength(128)
        self.name.setPlaceholderText("Nome della traccia")
        if mode!="type":
            self.form.addRow("Nome",self.name)
        else:
            self.name.hide()
        self.bars = QSpinBox()
        self.bars.setRange(1,128)
        self.bars.setValue(4)
        self.form.addRow("Battute",self.bars)
        self.program = QSpinBox()
        self.program.setRange(0,127)
        if self.base:
            self.program.setValue(self.project.sources[self.base.source].program)
        self.form.addRow("Strumento GM (0–127)",self.program)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.hint.setObjectName("hint")
        self.hint.setTextFormat(Qt.PlainText)
        if mode=="record":
            self.dest = QComboBox()
            self.form.addRow("Destinazione",self.dest)
            self.device = QComboBox()
            self.device.setMinimumWidth(355)
            self.device.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            self.form.addRow("Periferica",self.device)
            self.channel = QComboBox()
            self.form.addRow("Ingresso",self.channel)
            self.backing = QCheckBox("Ascolta il mix durante la registrazione")
            self.backing.setEnabled(bool(editor.project and self.frame<self.project.duration))
            self.backing.setChecked(self.backing.isEnabled())
            self.form.addRow("",self.backing)
            path = QHBoxLayout()
            default = Path(QStandardPaths.writableLocation(QStandardPaths.MusicLocation) or Path.home())
            self.folder = QLineEdit(editor.settings.value("record/folder",str(default/"Litti Garage Studio"/"Registrazioni")))
            self.folder.setReadOnly(True)
            self.folder.setToolTip(self.folder.text())
            path.addWidget(self.folder)
            self.choose = QPushButton("Sfoglia")
            self.choose.clicked.connect(self.browse)
            self.choose.setAutoDefault(False)
            path.addWidget(self.choose)
            self.form.addRow("File originali",path)
            self.level = QProgressBar()
            self.level.setRange(0,100)
            self.level.setTextVisible(False)
            self.level.setFixedHeight(10)
            body.addWidget(self.level)
            self.device.currentIndexChanged.connect(self.channels)
            self.dest.currentIndexChanged.connect(self.destination)
        body.addWidget(self.hint)
        bottom = QHBoxLayout()
        bottom.addStretch()
        body.addLayout(bottom)
        self.cancel = QPushButton("Annulla")
        self.cancel.clicked.connect(self.reject)
        self.action = QPushButton({"new":"Crea traccia","type":"Applica","record":"●  Avvia registrazione"}[mode])
        self.action.setObjectName("red" if mode=="record" else "primary")
        self.action.clicked.connect(self.submit)
        bottom.addWidget(self.cancel)
        bottom.addWidget(self.action)
        self.action.setDefault(True)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.kind.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def browse(self):
        path = QFileDialog.getExistingDirectory(self,"Salva le registrazioni in",self.folder.text())
        if path:
            self.folder.setText(path)
            self.folder.setToolTip(path)

    def refresh(self):
        kind = self.kind.currentData()
        midi = kind in ("midi","drums")
        self.name.setPlaceholderText(KINDS[kind]+" "+str(len(self.project.lanes())+1))
        self.form.setRowVisible(self.program,kind=="midi")
        self.form.setRowVisible(self.bars,midi and self.mode=="new")
        if self.mode=="type":
            self.hint.setText("La modifica si applica a tutte le regioni della traccia. Puoi annullarla con Ctrl+Z.")
        elif self.mode=="new":
            self.hint.setText("Crea una regione al cursore e aggiungi le note con Note MIDI." if midi else
                              "La traccia sarà vuota. Selezionala per registrare o importa un file audio.")
        else:
            self.dest.clear()
            self.dest.addItem("Nuova traccia",None)
            if self.base and self.initial==kind:
                self.dest.addItem(f"Traccia {self.track}   ·   {self.base.name[:38]}",self.track)
                if self.base.empty:
                    self.dest.setCurrentIndex(1)
            self.device.clear()
            try:
                self.devices = inputs(midi)
                for d in self.devices:
                    self.device.addItem(d["name"]+"   ·   "+d["api"],d)
                index = self.device.findText(self.editor.settings.value("record/"+kind,""))
                if index>=0:
                    self.device.setCurrentIndex(index)
            except Exception as exc:
                self.device.clear()
                self.hint.setText(str(exc))
            self.channels()
            self.destination()
            self.adjustSize()

    def destination(self):
        selected = self.dest.currentData() is not None
        self.form.setRowVisible(self.name,not selected)
        self.program.setEnabled(not selected)
        if selected:
            self.program.setValue(self.project.sources[self.base.source].program)
        if self.device.count():
            msg = "Aggiunge una regione. Le parti sovrapposte suoneranno insieme." if selected else (
                "Per usare la traccia selezionata scegli il suo tipo ("+KINDS[self.initial]+")."
                if self.base and self.initial!=self.kind.currentData() else "Ogni registrazione crea una nuova traccia.")
            self.hint.setText(msg+" Il loop è sospeso durante la registrazione. Usa le cuffie per ascoltare il mix.")

    def channels(self):
        self.channel.clear()
        d = self.device.currentData()
        kind = self.kind.currentData()
        if d:
            if kind in ("midi","drums"):
                self.channel.addItem("Tutti i canali",None)
                for i in range(16):
                    self.channel.addItem("Canale "+str(i+1),i)
            else:
                stereo = kind=="stereo"
                for i in range(d["channels"]-int(stereo)):
                    self.channel.addItem(f"Canali {i+1} + {i+2}" if stereo else f"Canale {i+1}",i)
            self.destination()
        self.action.setEnabled(self.channel.count()>0)
        if not self.channel.count():
            self.hint.setText("Nessuna porta MIDI disponibile. Collega un controller e riapri il pannello."
                              if kind in ("midi","drums") else "Ingresso non disponibile. Prova un altro dispositivo o il tipo mono.")

    def submit(self):
        if self.capture:
            self.stop()
            return
        kind = self.kind.currentData()
        name = self.name.text().strip() or self.name.placeholderText()
        try:
            if self.mode=="new":
                self.result_index = self.project.new_track(kind,name,self.frame,self.bars.value(),self.program.value())
            elif self.mode=="type":
                self.project.change_type(self.track,kind,self.program.value())
                self.result_index = self.editor.view.index
            else:
                cap = Capture(self.project,self.frame,kind,self.device.currentData(),self.channel.currentData(),
                              self.folder.text(),self.backing.isChecked(),self.program.value())
                cap.start()
                self.capture = cap
                self.editor.settings.setValue("record/folder",self.folder.text())
                self.editor.settings.setValue("record/"+kind,self.device.currentText())
                for widget in (self.kind,self.dest,self.name,self.device,self.channel,self.program,
                               self.backing,self.choose,self.cancel):
                    widget.setEnabled(False)
                self.action.setText("■  Ferma e inserisci")
                self.hint.setText("Registrazione in corso   •   "+cap.path.name)
                self.timer.start(50)
                return
            self.accept()
        except Exception as exc:
            QMessageBox.warning(self,self.windowTitle(),str(exc))

    def tick(self):
        cap = self.capture
        elapsed = cap.elapsed()
        frame = self.frame+round(elapsed*RATE)
        self.time.setText(clock(frame))
        self.editor.view.cursor = frame
        self.editor.view.update()
        self.level.setValue(min(100,int(cap.peak*100)))
        self.level.setStyleSheet("QProgressBar::chunk{background:#ff565b;}" if cap.peak>=.99 else "")
        cap.peak = 0
        error = cap.check()
        if error or elapsed>=cap.limit:
            self.stop(error)

    def stop(self,error=None):
        self.timer.stop()
        cap,self.capture = self.capture,None
        self.editor.tick()
        try:
            if error:
                cap.close()
                raise RuntimeError(error)
            name = self.base.name if self.dest.currentData() is not None else (
                self.name.text().strip() or self.name.placeholderText())
            self.result_index = cap.finish(name,self.dest.currentData())
        except Exception as exc:
            message = str(exc)
            if cap.path.is_file():
                message += "\nControlla il file originale in "+str(cap.path)
            QMessageBox.warning(self,"Registrazione",message)
            super().reject()
            return
        if cap.xruns:
            QMessageBox.warning(self,"Registrazione",f"Il driver ha segnalato {cap.xruns} interruzioni. Verifica la registrazione.")
        self.accept()

    def reject(self):
        if self.capture:
            self.stop()
        else:
            super().reject()
