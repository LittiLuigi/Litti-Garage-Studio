"""Interfaccia nativa Windows di Litti Garage Studio."""
from pathlib import Path
import copy
import sys
import numpy as np
import sounddevice as sd
from PySide6.QtCore import Qt, QTimer, QSettings
from PySide6.QtGui import QShortcut, QKeySequence, QPainter, QIcon, QPixmap
from PySide6.QtWidgets import (QApplication, QWidget, QLabel, QPushButton, QHBoxLayout,
    QVBoxLayout, QLineEdit, QDoubleSpinBox, QScrollBar, QMessageBox, QFileDialog,
    QComboBox, QProgressBar, QAbstractSpinBox)
from studio import Session, RATE
from dialogs import ExportDialog, NotesDialog
from track_panel import TrackPanel, KINDS
from menus import Menus, MENU_STYLE
from audio_panel import AudioPanel, busy, report
from mixer import Mixer, duration
from separate import separate
from timeline import Timeline, LEFT, HEADER, clock, box

STYLE = MENU_STYLE + """
QWidget { background:#151b24; color:#dfe7f3; font: 12px 'Segoe UI'; }
QLabel {background: transparent}
QLabel#brand {font: 700 17px 'Segoe UI'; color:#f3f7fa;}
QLabel#clock {font: 600 21px 'Consolas'; color:#66e8c9; padding:6px 12px;
              background:#0b1119; border-radius:6px;}
QLabel#muted {color:#9eafc3; font: 600 11px 'Segoe UI';}
QLineEdit,QDoubleSpinBox,QComboBox {background:#0e141e; border:1px solid #323e4e;
              border-radius:5px; padding:5px; min-height:19px;}
QComboBox QAbstractItemView {background:#1d2634;selection-background-color:#335961;}
QPushButton {font-weight:600; padding:7px 12px; background:#273140; border:1px solid #364354;
             border-radius:6px; min-height:17px;}
QPushButton:checked {background:#216456; color:white;} QPushButton:hover {background:#344356;} QPushButton:pressed {background:#465567;}
QPushButton:disabled {color:#657084;}
QPushButton#primary {background:#58ddbf; color:#0a2522; border-color:#58ddbf;}
QPushButton#primary:hover {background:#86f0d7;}
QPushButton#loop:checked {background:#ffda79; color:#2b210b; border-color:#ffda79;}
QPushButton#record {color:#ffd9df; background:#582630; border-color:#9c404d;}
QPushButton#record:hover {background:#903442;}
QScrollBar {background:#10151d; width:12px; height:12px;}
QScrollBar::handle {background:#465465; border-radius:5px; min-height:25px; min-width:25px;}
QScrollBar::add-line,QScrollBar::sub-line {width:0px; height:0px;}
QScrollBar::add-page,QScrollBar::sub-page {background:none;}
QProgressBar {background:#0b1018; border:0px; border-radius:3px;}
QProgressBar::chunk {background:#55dcb5; border-radius:3px;}
"""


def key_label(key):
    return {"start":"inizio", "length":"durata", "trim":"taglio", "name":"nome",
            "fade_in":"fade in", "fade_out":"fade out", "pan":"pan",
            "clip_gain":"volume regione", "gain":"volume traccia"}[key]


def logo():
    icon = QPixmap(64, 64)
    icon.fill(Qt.transparent)
    p = QPainter(icon)
    p.setRenderHint(QPainter.Antialiasing)
    box(p, 0, 0, 64, 64, "#203c40", 15)
    for i, size in enumerate((16, 31, 45, 24, 13)):
        box(p, 11+i*9, (64-size)/2, 6, size, "#65eed1", 3)
    p.end()
    return icon


def text(value="", style="muted"):
    label = QLabel(value)
    label.setObjectName(style)
    return label


def button(name, handler, primary=False, tip=""):
    widget = QPushButton(name)
    widget.setFocusPolicy(Qt.NoFocus)
    widget.clicked.connect(lambda: handler())
    widget.setCursor(Qt.PointingHandCursor)
    widget.setToolTip(tip or name)
    if primary:
        widget.setObjectName("primary")
    return widget


def row(parent, margin=12):
    layout = QHBoxLayout()
    layout.setContentsMargins(margin, 0, margin, 0)
    layout.setSpacing(7)
    parent.addLayout(layout)
    return layout


class Editor(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Litti Garage Studio")
        self.setWindowIcon(QIcon(logo()))
        self.setAcceptDrops(True)
        self.resize(1240, 865)
        self.settings = QSettings("Litti", "Garage Studio")
        self.project = self.stream = None
        self.engine = Mixer()
        self.monitor = None
        self.underruns = 0
        self.dirty = False
        self.undo_stack = []
        self.redo_stack = []
        self.saved_tracks = []
        self.position = 0
        self.active_loop = None
        self.peak = 0
        self.view = Timeline()
        body = QVBoxLayout(self)
        body.setContentsMargins(0, 4, 0, 9)
        body.setSpacing(10)
        head = row(body)
        symbol = QLabel()
        symbol.setPixmap(logo().scaled(33, 33, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        head.addWidget(symbol)
        head.addWidget(text("Litti Garage Studio", "brand"))
        head.addSpacing(4)
        self.recent = QComboBox()
        self.recent.setMinimumWidth(140)
        self.recent.setMaximumWidth(330)
        self.recent.activated.connect(self.select_recent)
        head.addWidget(self.recent, 1)
        head.addStretch()
        head.addWidget(button("Nuovo", self.new))
        head.addWidget(button("+  Traccia",self.track_panel,tip="Nuova traccia  •  Ctrl+Maiusc+N"))
        rec = button("●  Registra",lambda:self.track_panel("record"),tip="Scegli periferica e avvia registrazione  •  R")
        rec.setObjectName("record")
        head.addWidget(rec)
        head.addWidget(button("Apri .band", self.pick_band, tip="Seleziona la cartella GarageBand  •  Ctrl+O"))
        head.addWidget(button("Importa", self.import_files, tip="Aggiungi audio o MIDI al cursore  •  Ctrl+I"))
        head.addWidget(button("Salva", self.save, tip="Salva la sessione con nome  •  Ctrl+S"))
        head.addWidget(button("Esporta", self.export, True))
        transport = row(body)
        transport.addWidget(button("|◀", self.rewind, tip="Torna all’inizio del loop o del progetto  •  Home"))
        self.play = button("▶  Play", self.toggle, True, "Riproduci / Pausa  •  Spazio")
        self.play.setFixedWidth(87)
        transport.addWidget(self.play)
        transport.addWidget(button("■", self.stop, tip="Stop e ritorno all’inizio"))
        self.loop_button = button("↻  Loop",self.toggle_loop,tip="Trascina sul righello o ripeti la regione selezionata  •  L")
        self.loop_button.setObjectName("loop")
        self.loop_button.setCheckable(True)
        transport.addWidget(self.loop_button)
        self.fx_button = button("EQ ed effetti",self.effects,tip="Regola il suono della traccia  •  Ctrl+E")
        transport.addWidget(self.fx_button)
        transport.addStretch()
        self.time = text("00:00.000", "clock")
        transport.addWidget(self.time)
        self.tempo = text()
        transport.addWidget(self.tempo)
        self.level = QProgressBar()
        self.level.setFixedSize(72, 7)
        self.level.setTextVisible(False)
        transport.addWidget(self.level)
        transport.addStretch()
        self.scissors = button("✂  Forbici", lambda: None, tip="Taglia con un clic  •  Ctrl+T     Puntatore  •  Esc")
        self.scissors.setCheckable(True)
        transport.addWidget(self.scissors)
        self.snap = button("Griglia 1/16", self.snap_toggle, tip="Allinea gli spostamenti ai sedicesimi")
        self.snap.setCheckable(True)
        transport.addWidget(self.snap)
        transport.addWidget(button("−", lambda: self.zoom(.5)))
        transport.addWidget(button("Adatta", self.fit))
        transport.addWidget(button("+", lambda: self.zoom(2)))
        content = row(body, 0)
        content.setSpacing(0)
        content.addWidget(self.view, 1)
        self.vertical = QScrollBar(Qt.Vertical)
        self.vertical.valueChanged.connect(self.scroll)
        content.addWidget(self.vertical)
        body.setStretchFactor(content, 1)
        self.horizontal = QScrollBar(Qt.Horizontal)
        self.horizontal.valueChanged.connect(self.scroll)
        body.addWidget(self.horizontal)
        self.view.resized.connect(self.bars)
        self.view.scroll.connect(lambda delta: self.vertical.setValue(self.vertical.value()+delta))
        self.view.selected.connect(self.inspect)
        self.view.changed.connect(self.changed)
        self.view.begin.connect(self.checkpoint)
        self.view.cut.connect(self.split)
        self.view.seek.connect(self.seek)
        self.view.loopSelected.connect(self.set_loop)
        inspector = row(body)
        self.fields = {}
        main_controls = inspector
        tools = row(body)
        self.region = text()
        tools.addWidget(self.region)
        tools.addStretch()
        self.note_button = button("Note MIDI", self.note_editor)
        tools.addWidget(self.note_button)
        tools.addWidget(button("Duplica", self.duplicate, tip="Ripeti la regione alla fine  •  Ctrl+R"))
        tools.addWidget(button("Elimina", self.remove, tip="Rimuovi la regione selezionata"))
        tools.addWidget(button("Silenzia regione", self.mute_clip))
        self.redo_button = button("Ripristina", self.redo)
        tools.addWidget(self.redo_button)
        for key, title, low, high, decimals in [
            ("name", "Nome traccia", 0, 0, 0), ("start", "Inizio (s)", 0, 7200, 5),
            ("trim", "Taglio (s)", 0, 7200, 5), ("length", "Durata (s)", 0, 7200, 5),
            ("gain", "Traccia dB", -60, 12, 1), ("pan", "Pan  L / R", -1, 1, 2),
            ("clip_gain", "Regione dB", -60,12,1), ("fade_in","Fade in (s)",0,3600,3),
            ("fade_out","Fade out (s)",0,3600,3)]:
            if key=="clip_gain":
                inspector = tools
            column = QVBoxLayout()
            column.setSpacing(4)
            column.addWidget(text(title))
            if key == "name":
                field = QLineEdit()
                field.setMinimumWidth(110)
            else:
                field = QDoubleSpinBox()
                field.setDecimals(decimals)
                field.setRange(low, high)
                field.setSingleStep(.01 if decimals > 1 else .5)
                field.setButtonSymbols(QAbstractSpinBox.NoButtons)
                field.setFixedWidth(89 if decimals == 5 else 72)
                field.setKeyboardTracking(False)
            field.editingFinished.connect(lambda k=key: self.apply_field(k))
            self.fields[key] = field
            column.addWidget(field)
            inspector.addLayout(column, 1 if key == "name" else 0)
        inspector = main_controls
        inspector.addWidget(button("Dividi", self.split, tip="Dividi sulla stessa traccia  •  Ctrl+D"), 0, Qt.AlignBottom)
        self.undo_button = button("Annulla", self.undo)
        inspector.addWidget(self.undo_button, 0, Qt.AlignBottom)
        bottom = row(body)
        self.info = text("Apri una cartella GarageBand o trascinala nella finestra")
        bottom.addWidget(self.info)
        bottom.addStretch()
        self.loop_info = text()
        bottom.addWidget(self.loop_info)
        self.menus = Menus(self,body)
        QShortcut(QKeySequence("Space"), self, activated=self.toggle)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(40)
        self.refresh_recent()
        self.inspect()

    def refresh_recent(self):
        self.recent.clear()
        self.recent.addItem("Progetti recenti", "")
        local = Path(sys.executable if getattr(sys, "frozen", False) else __file__).parent
        bundled = sorted((local/"Sessioni").glob("*.band"), reverse=True)
        for path in dict.fromkeys(self.settings.value("recent", [], type=list)+list(map(str, bundled))):
            self.recent.addItem(Path(path).stem.replace("\uf022", "-"), path)

    def select_recent(self, i):
        if i:
            self.open(self.recent.itemData(i))

    def remember(self, path):
        paths = [str(path)] + self.settings.value("recent", [], type=list)
        self.settings.setValue("recent", list(dict.fromkeys(paths))[:8])
        self.refresh_recent()
        self.recent.setCurrentIndex(1)

    def confirm(self):
        if not self.dirty:
            return True
        choice = QMessageBox.question(self, "Sessione modificata", "Salvare prima di continuare?",
                                     QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        return choice == QMessageBox.Discard or (choice == QMessageBox.Save and self.save())

    def error(self, exc):
        QMessageBox.warning(self, "Litti Garage Studio", str(exc))

    def snap_toggle(self):
        self.view.snap = self.snap.isChecked()

    def new(self):
        if not self.confirm():
            return
        self.stop()
        self.project = self.view.session = None
        self.view.index = 0
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.saved_tracks = []
        self.view.guide = None
        self.dirty = False
        self.recent.setCurrentIndex(0)
        self.tempo.clear()
        self.region.clear()
        self.info.setText("Importa audio o MIDI per iniziare")
        self.setWindowTitle("Litti Garage Studio")
        self.inspect()

    def track_panel(self,mode="new"):
        if mode=="type" and not self.project:
            return
        self.pause()
        label = {"new":"Nuova traccia","type":"Tipo di traccia","record":"Registrazione"}[mode]
        before = self.snapshot(label)
        panel = TrackPanel(self,mode)
        try:
            if panel.exec():
                self.commit_track(before,panel.project,panel.result_index)
        finally:
            if panel.capture:
                panel.capture.close()
            panel.deleteLater()

    def commit_track(self,before,project,index):
        self.undo_stack.append(before)
        self.project = project
        self.view.load(project)
        self.view.index = index
        self.bars()
        self.changed()
        t = project.tracks[index]
        self.vertical.setValue((project.lane_number(t)-1)*self.view.row)
        self.seek(before[-1])

    def drop_track(self):
        if not self.project:
            return
        self.pause()
        track = self.selected_track()
        group = self.project.lanes()[track-1]
        if QMessageBox.question(self,"Elimina traccia",
                f"Eliminare la traccia {track} «{group[0].name}» e tutte le sue regioni? "
                "I file originali restano sul disco.",QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:
            return
        self.checkpoint("Elimina traccia")
        self.project.remove_track(track)
        if self.project.tracks:
            self.view.index = self.project.first_region(min(track,len(self.project.lanes())))-1
            self.bars()
            self.seek(self.position)
            self.changed()
        else:
            self.project = self.view.session = None
            self.view.index = self.view.cursor = self.position = 0
            self.horizontal.setRange(0,0)
            self.vertical.setRange(0,0)
            self.time.setText(clock(0))
            self.region.clear()
            self.tempo.clear()
            self.info.setText("Nessuna traccia   •   Ctrl+Z per ripristinare")
            self.setWindowTitle("Litti Garage Studio")
            self.redo_stack.clear()
            self.dirty = False
            self.inspect()

    def import_files(self):
        paths = QFileDialog.getOpenFileNames(self,"Importa audio, MIDI o la prima traccia di un video","",
            "Audio, MIDI e video (*.wav *.mp3 *.m4a *.aac *.aif *.aiff *.flac *.ogg *.opus *.caf *.wma *.mid *.midi *.mp4 *.mov *.m4v *.mkv *.avi *.webm);;Tutti (*.*)")[0]
        if paths:
            self.add_files(paths)

    def add_files(self, paths):
        self.pause()
        before = self.snapshot("Importa file")
        project = self.project or Session()
        if self.project and len(paths)==1 and Path(paths[0]).suffix.lower() not in (".mid",".midi"):
            t = project.tracks[self.view.index]
            if t.empty and project.sources[t.source].audio:
                try:
                    index = project.attach_audio(paths[0],self.position,self.selected_track())
                except Exception as exc:
                    self.error(exc)
                    return
                self.commit_track(before,project,index)
                return
        previous = len(project.tracks)
        cursor = self.view.cursor if previous else 0
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            project.add(paths, cursor)
        except Exception as exc:
            self.error(exc)
            return
        finally:
            QApplication.restoreOverrideCursor()
        self.undo_stack.append(before)
        self.project = project
        self.view.load(project)
        self.view.index = previous
        self.bars()
        self.vertical.setValue(self.vertical.maximum())
        self.changed()
        self.seek(cursor)
        if project.warnings:
            self.error("\n".join(sorted(project.warnings)))

    def pick_band(self):
        self.open(QFileDialog.getExistingDirectory(self, "Seleziona una cartella .band"))

    def pick_session(self):
        self.open(QFileDialog.getOpenFileName(self, "Apri sessione", "", "Litti Garage Studio (*.litti)")[0])

    def open(self, path):
        if not path or not self.confirm():
            return
        self.pause()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            project = Session(path)
        except Exception as exc:
            self.error("Impossibile aprire il progetto. Controlla il disco di origine.\n"+str(exc))
            return
        finally:
            QApplication.restoreOverrideCursor()
        self.project = project
        self.view.load(project)
        self.undo_stack.clear()
        self.clear_loop()
        self.redo_stack.clear()
        self.saved_tracks = copy.deepcopy(project.tracks)
        self.dirty = False
        self.position = 0
        self.remember(path)
        self.bars()
        self.inspect()
        self.tick()
        if project.warnings:
            self.error("\n".join(sorted(project.warnings)))

    def save(self):
        if not self.project:
            return False
        self.pause()
        base = self.project.path
        name = (base.stem if base else "Brano")+" - modifica.band"
        target = QFileDialog.getSaveFileName(self, "Salva nuova versione .band", str(Path.home()/"Music"/name),
                                             "GarageBand (*.band)")[0]
        if not target:
            return False
        if not target.lower().endswith(".band"):
            target += ".band"
        template = None
        sources = self.project.sources
        needs_midi = any(not sources[t.source].audio for t in self.project.tracks)
        needs_audio = any(sources[t.source].audio for t in self.project.tracks)
        if (not self.project.folder or (needs_midi and not any(not s.audio and not s.imported for s in sources))
                or (needs_audio and not any(s.audio and not s.imported for s in sources))):
            QMessageBox.information(self,"Modello Mac",
                "Scegli un progetto .band con audio e MIDI da usare come modello. Il nuovo montaggio userà la sua configurazione degli strumenti.")
            template = QFileDialog.getExistingDirectory(self,"Modello GarageBand con audio e MIDI")
            if not template:
                return False
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.project.save(target, template)
            self.saved_tracks = copy.deepcopy(self.project.tracks)
            self.dirty = False
            self.remember(target)
            self.inspect()
            self.info.setText("Salvato .band  •  Compatibilità Mac da verificare")
            return True
        except Exception as exc:
            self.error(exc)
            return False
        finally:
            QApplication.restoreOverrideCursor()

    def export(self):
        if not self.project:
            return
        dialog = ExportDialog(self)
        if not dialog.exec():
            return
        self.pause()
        fmt = dialog.format.currentData()
        scope = dialog.scope.currentData()
        title = self.project.path.stem if self.project.path else "Brano"
        if scope == -1:
            parent = QFileDialog.getExistingDirectory(self,"Dove creare la cartella delle tracce")
            if not parent:
                return
            target = Path(parent)/(title+" - tracce "+fmt.upper())
            i = 1
            while target.exists():
                i += 1
                target = Path(parent)/(title+" - tracce "+fmt.upper()+" "+str(i))
        else:
            title += (" - traccia "+str(scope)) if scope else " - mix"
            target = QFileDialog.getSaveFileName(self,"Esporta", title+"."+fmt,fmt.upper()+" (*."+fmt+")")[0]
            if not target:
                return
            if not target.lower().endswith("."+fmt):
                target += "."+fmt
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            if scope == -1:
                self.project.stems(target, fmt, **dialog.options())
            else:
                self.project.export(target,scope or None,**dialog.options())
            self.info.setText("Esportato  •  "+Path(target).name)
        except Exception as exc:
            self.error(exc)
        finally:
            QApplication.restoreOverrideCursor()

    def selected_track(self):
        return self.project.lane_number(self.project.tracks[self.view.index])

    def effects(self):
        if self.project:
            panel = AudioPanel(self)
            try:
                panel.exec()
            finally:
                self.monitor = None
                panel.deleteLater()

    def analyze(self, mix=False):
        self.pause()
        track = None if mix else self.selected_track()
        try:
            stats = busy(self,"Misuro volume e picchi…",lambda:self.project.analyze(track))
            report(self,stats,"Mix" if mix else f"Traccia {track}")
        except Exception as exc:
            self.error(exc)

    def normalize(self, unit):
        from PySide6.QtWidgets import QInputDialog
        self.pause()
        label = "Picco in dBFS" if unit=="peak" else "Volume integrato in LUFS"
        target,ok = QInputDialog.getDouble(self,"Normalizza la traccia",label,-1 if unit=="peak" else -16,-60,0,1)
        if not ok:
            return
        track = self.selected_track()
        self.checkpoint("Normalizza traccia")
        try:
            gain = busy(self,"Calcolo il guadagno…",lambda:self.project.normalize(track,target,unit))
            self.changed()
            self.info.setText(f"Traccia {track}    •    Volume {gain:+.2f} dB    •    Verifica il risultato con Audio → Analizza traccia")
        except Exception as exc:
            self.undo_stack.pop()
            self.error(exc)

    def split_sources(self):
        self.pause()
        number = self.view.index+1
        try:
            data = self.project.separation_input(number)
            parts,device = busy(self,"Demucs separa voce, batteria, basso e altri strumenti…",lambda:separate(data))
        except Exception as exc:
            self.error(exc)
            return
        self.checkpoint("Separa in quattro tracce")
        cursor = self.position
        self.project.attach_parts(number,parts)
        self.view.load(self.project)
        self.view.index = len(self.project.tracks)-4
        self.bars()
        self.vertical.setValue(self.vertical.maximum())
        self.seek(cursor)
        self.changed()
        self.info.setText(f"Quattro tracce separate con {device.upper()}    •    Regione originale silenziata")

    def export_video(self):
        self.pause()
        source = QFileDialog.getOpenFileName(self,"Video da mantenere","","Video (*.mp4 *.mov *.mkv *.avi *.webm *.m4v)")[0]
        if not source:
            return
        path = Path(source)
        target = QFileDialog.getSaveFileName(self,"Nuovo video con il mix completo",
            str(path.with_name(path.stem+" - mix.mp4")),"Video (*.mp4 *.mov *.mkv)")[0]
        if not target:
            return
        try:
            busy(self,"Copio il video e sostituisco l’audio…",lambda:self.project.video(source,target))
            self.info.setText("Video esportato    •    "+Path(target).name)
        except Exception as exc:
            self.error(exc)

    def inspect(self):
        self.loop_button.setEnabled(bool(self.project))
        if not self.project:
            self.clear_loop()
        elif self.view.loop_range and self.view.loop_range[1]>self.project.duration:
            self.set_loop(self.view.loop_range[0],self.project.duration,bool(self.active_loop))
        self.fx_button.setEnabled(bool(self.project))
        self.fx_button.setText("EQ ed effetti")
        self.note_button.setEnabled(False)
        for key, field in self.fields.items():
            field.setEnabled(bool(self.project))
            if not self.project:
                continue
            t = self.project.tracks[self.view.index]
            if t.empty and self.project.sources[t.source].audio and key not in ("name","gain","pan"):
                field.setEnabled(False)
            value = getattr(t, key)
            if key == "name":
                field.setText(value)
                field.setCursorPosition(0)
            else:
                field.setValue(value/RATE if key in ("start", "length", "trim", "fade_in", "fade_out") else value)
        if self.project:
            title = (self.project.path or Path("Brano")).stem.replace("\uf022", "-")
            self.setWindowTitle(("• " if self.dirty else "") + title + "   —   Litti Garage Studio")
            s = self.project.sources[t.source]
            if t.fx:
                self.fx_button.setText("EQ ed effetti  ●")
            self.note_button.setEnabled(s.audio is None)
            kind = KINDS[self.project.track_type(t)]
            lane = self.project.lane_number(t)
            group = self.project.lanes()[lane-1]
            number = next(i for i,clip in enumerate(group,1) if clip is t)
            self.region.setText(f"REGIONE   {number} / {len(group)}" + ("    MUTE" if t.clip_mute else ""))
            if t.empty and s.audio:
                self.region.setText("TRACCIA VUOTA")
            self.info.setText(f"Traccia {lane}     •     {kind}     •     44,1 kHz     •     Inizio {clock(t.start)}")
            self.tempo.setText("  %g BPM    4/4    •    %s  " % (self.project.bpm, clock(self.project.duration)))
        self.menus.refresh()
        self.view.update()

    def snapshot(self, label):
        tracks = copy.deepcopy(self.project.tracks) if self.project else []
        return label, self.project, tracks, self.view.index, self.position

    def checkpoint(self, label="Modifica regione"):
        self.undo_stack.append(self.snapshot(label))

    def changed(self):
        self.redo_stack.clear()
        self.undo_stack = self.undo_stack[-80:]
        self.dirty = self.project.tracks != self.saved_tracks
        self.inspect()

    def apply_field(self, key):
        if not self.project:
            return
        i = self.view.index
        t = self.project.tracks[i]
        field = self.fields[key]
        value = field.text() if key == "name" else field.value()
        if key in ("start", "trim", "length", "fade_in", "fade_out"):
            value = round(value*RATE)
        if getattr(t, key) == value:
            return
        changes = {key: value}
        if key == "trim":
            changes["length"] = t.length+t.trim-value
        try:
            self.checkpoint("Modifica " + key_label(key))
            self.project.edit(i+1, **changes)
            self.view.span = max(self.view.span, self.project.duration)
            self.bars()
            self.changed()
        except ValueError as exc:
            self.undo_stack.pop()
            self.inspect()
            self.error(exc)

    def note_editor(self):
        if not self.project or not self.note_button.isEnabled():
            return
        self.pause()
        NotesDialog(self).exec()

    def split(self):
        if self.project:
            self.checkpoint("Dividi regione")
            try:
                frame = self.view.snap_frame(self.view.cursor)
                self.project.split(self.view.index+1, frame)
                self.view.index += 1
                self.seek(frame)
                self.bars()
                self.changed()
            except ValueError as exc:
                self.undo_stack.pop()
                self.error(exc)

    def duplicate(self):
        if self.project:
            self.checkpoint("Duplica regione")
            try:
                self.project.duplicate(self.view.index+1)
            except ValueError as exc:
                self.undo_stack.pop()
                self.error(exc)
                return
            self.view.index += 1
            self.view.span = max(self.view.span,self.project.duration)
            self.bars()
            self.changed()

    def mute_clip(self):
        if self.project:
            self.checkpoint("Silenzio della regione")
            t = self.project.tracks[self.view.index]
            self.project.edit(self.view.index+1, clip_mute=not t.clip_mute)
            self.changed()

    def remove(self):
        if self.project and len(self.project.tracks)>1:
            self.checkpoint("Elimina regione")
            self.project.remove(self.view.index+1)
            self.view.index = min(self.view.index,len(self.project.tracks)-1)
            self.bars()
            self.changed()

    def restore(self, source, destination, steps=1):
        if not source or self.view.drag:
            return
        self.pause()
        previous = self.project
        for _ in range(min(steps,len(source))):
            label, project, tracks, index, position = source.pop()
            destination.append(self.snapshot(label))
            self.project = project
            if project:
                project.tracks = tracks
            self.view.index = index
            self.position = position
        self.dirty = bool(project) and tracks != self.saved_tracks
        self.view.guide = None
        if project:
            if previous is not project:
                self.view.load(project)
                self.view.index = index
            self.view.span = max(self.view.span, project.duration)
            self.bars()
            self.seek(position)
            top = (project.lane_number(tracks[index])-1)*self.view.row
            if top < self.vertical.value() or top+self.view.row > self.vertical.value()+self.vertical.pageStep():
                self.vertical.setValue(top)
        else:
            self.view.session = None
            self.tempo.clear()
            self.region.clear()
            self.time.setText(clock(0))
            self.info.setText("Nessuna traccia")
            self.setWindowTitle("Litti Garage Studio")
            self.vertical.setRange(0,0)
            self.horizontal.setRange(0,0)
        self.inspect()

    def redo(self):
        self.restore(self.redo_stack,self.undo_stack)

    def undo(self):
        self.restore(self.undo_stack,self.redo_stack)

    def bars(self):
        if not self.project:
            return
        v = self.view
        self.vertical.setRange(0, max(0, v.row*len(self.project.lanes())+HEADER-v.height()))
        self.vertical.setPageStep(v.height()-HEADER)
        visible = int((v.width()-LEFT-28)/v.scale)
        self.horizontal.setRange(0, max(0, v.span-visible))
        self.horizontal.setPageStep(visible)
        self.scroll()

    def scroll(self):
        self.view.left = self.horizontal.value()
        self.view.top = self.vertical.value()
        self.view.update()

    def zoom(self, factor):
        if self.project:
            self.view.zoom = min(128, max(1, self.view.zoom*factor))
            self.bars()
            self.horizontal.setValue(self.view.cursor-self.horizontal.pageStep()//2)

    def fit(self):
        if self.project:
            self.view.fit()

    def clear_loop(self):
        self.active_loop = self.view.loop_range = None
        self.refresh_loop()

    def set_loop(self, start, end, enabled=True):
        if not self.project:
            return
        start,end = max(0,start),min(end,self.project.duration)
        if start>=end:
            self.clear_loop()
            return
        self.view.loop_range = (start,end)
        self.active_loop = self.view.loop_range if enabled else None
        self.refresh_loop()
        if enabled:
            self.seek(start)

    def loop_region(self):
        if self.project:
            clip = self.project.tracks[self.view.index]
            self.set_loop(clip.start,clip.start+clip.length)

    def toggle_loop(self):
        if self.active_loop:
            self.active_loop = None
            self.refresh_loop()
        elif self.view.loop_range:
            self.set_loop(*self.view.loop_range)
        else:
            self.loop_region()

    def refresh_loop(self):
        enabled = bool(self.active_loop)
        self.view.loop_enabled = enabled
        self.loop_button.setChecked(enabled)
        self.menus.loop.setChecked(enabled)
        self.menus.clear_loop.setEnabled(bool(self.view.loop_range))
        if self.view.loop_range:
            a,b = self.view.loop_range
            mode = "Loop attivo" if enabled else "Loop sospeso"
            self.loop_info.setText(f"{mode}    {clock(a)}  →  {clock(b)}     •     L  Loop")
        else:
            self.loop_info.setText("M  Silenzia     S  Solo     L  Loop     Spazio  Play / Pausa")
        self.view.update()

    def audio_callback(self, data, frames, timing, status):
        if status and status.output_underflow:
            self.underruns += 1
        pos = self.position
        watch = self.monitor
        loop = self.active_loop
        block = self.engine.render(self.project,pos,frames,monitor=watch,loop=loop)
        self.peak = max(self.peak, float(np.max(np.abs(block))))
        np.clip(block, -1, 1, out=data)
        if self.position == pos and self.active_loop is loop:
            self.position = self.engine.cursor
        if not self.active_loop and self.position >= duration(self.project.tracks,watch):
            raise sd.CallbackStop

    def pause(self):
        if self.stream is not None:
            self.stream.abort()
            self.stream.close()
            self.stream = None
        self.play.setText("▶  Play")
        self.level.setValue(0)
        self.peak = 0

    def stop(self):
        self.pause()
        self.rewind()

    def rewind(self):
        self.seek(self.active_loop[0] if self.active_loop else 0)

    def toggle(self):
        if not self.project:
            return
        if self.stream:
            self.pause()
            return
        if self.position >= self.play_length():
            self.seek(0)
        try:
            self.engine = Mixer()
            self.underruns = 0
            self.stream = sd.OutputStream(samplerate=RATE, channels=2, dtype="float32",
                                          blocksize=512, latency="low",callback=self.audio_callback)
            self.stream.start()
            self.play.setText("Ⅱ  Pausa")
        except Exception as exc:
            self.pause()
            self.error(exc)

    def play_length(self):
        if all(t.empty for t in self.project.tracks):
            return self.view.visible_duration()
        return duration(self.project.tracks,self.monitor)

    def seek(self, frame):
        if self.project:
            if self.active_loop and not self.active_loop[0]<=frame<self.active_loop[1]:
                self.toggle_loop()
            self.position = min(self.play_length(), max(0, frame))
            self.tick()

    def tick(self):
        if not self.project:
            return
        if self.stream and not self.stream.active:
            self.pause()
        if self.stream:
            if self.peak > 1:
                self.level.setStyleSheet("QProgressBar::chunk {background:#f36d68;}")
            elif self.level.styleSheet():
                self.level.setStyleSheet("")
            self.level.setValue(min(100, round(self.peak*100)))
            self.peak = 0
        position = min(self.position, self.play_length())
        if self.view.cursor != position or self.time.text() != clock(position):
            self.view.cursor = position
            selecting = self.view.drag and self.view.drag[0]=="ruler"
            if not selecting and not self.view.left <= position <= self.view.left+self.horizontal.pageStep():
                self.horizontal.setValue(position)
            self.time.setText(clock(position))
            self.view.update()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if paths and Path(paths[0]).suffix.lower() in (".band",".litti"):
            self.open(paths[0])
        elif paths:
            self.add_files(paths)

    def closeEvent(self, event):
        self.pause()
        if not self.confirm():
            event.ignore()


def open_arguments(editor, args):
    if not args:
        if editor.recent.count() > 1:
            editor.select_recent(1)
        return
    editor.open(args[0])
    if len(args)>1 and args[1]=="--loop" and editor.project:
        try:
            a,b = (round(float(value)*RATE) for value in args[2:])
            if not 0 <= a < b <= editor.project.duration:
                raise ValueError()
        except (ValueError,OverflowError):
            editor.error("Usa --loop INIZIO FINE in secondi entro la durata del progetto.")
            return
        editor.set_loop(a,b)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    editor = Editor()
    editor.showMaximized()
    open_arguments(editor,sys.argv[1:])
    sys.exit(app.exec())
