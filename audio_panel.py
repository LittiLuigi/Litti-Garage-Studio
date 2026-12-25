"""Controllo del mixer in riproduzione, senza riaprire il dispositivo audio."""
from dataclasses import replace
from PySide6.QtCore import Qt, QThread, QPointF, QTimer
from PySide6.QtGui import QPainter, QColor, QPen, QPainterPath, QShortcut, QKeySequence
from PySide6.QtWidgets import (QDialog,QLabel,QPushButton,QSlider,QVBoxLayout,QHBoxLayout,QGridLayout,
                               QDoubleSpinBox,QComboBox,QMessageBox,QProgressBar,QWidget,QTabWidget,QButtonGroup)
import numpy as np
from garage import RATE
from dsp import PARAMS, DEFAULTS, PRESETS, SPACES, SPACE_KEYS, checked, process, db
from mixer import Monitor
from timeline import clock

STYLE = """
QSlider::groove:horizontal { background:#36485e; height:4px; border-radius:2px; }
QSlider::sub-page:horizontal { background:#52bfae; border-radius:2px; }
QSlider::handle:horizontal { background:#dbfff7; width:12px; margin:-4px 0; border-radius:6px; }
QLabel#section {color:#6ee6cc; font:600 12px 'Segoe UI';}
QLabel#meter {color:#cfdee9; font:12px 'Consolas';}
QTabWidget::pane {border:1px solid #354354; border-radius:5px;}
QTabBar::tab {background:#202b39; padding:7px 16px; color:#b9c8d9;}
QTabBar::tab:selected {background:#2b4350; color:#7ff2d8; border-bottom:2px solid #66e4c8;}
QPushButton:checked {background:#216456; color:white; border:1px solid #64dac2;}
QPushButton#bypass:checked {background:#835326; border-color:#ffb967;}
QPushButton#loop:checked {background:#ffda79; color:#2b210b; border-color:#ffda79;}
QDoubleSpinBox {padding:2px 6px; min-height:17px;}
"""


class Job(QThread):
    def run(self):
        try:
            self.result = self.work()
        except Exception as exc:
            self.error = exc


class WaitDialog(QDialog):
    def reject(self):
        if not self.job.isRunning():
            super().reject()


def busy(parent,title,work):
    dialog = WaitDialog(parent)
    dialog.setWindowTitle("Litti Garage Studio")
    dialog.setWindowFlag(Qt.WindowCloseButtonHint,False)
    dialog.setMinimumWidth(420)
    layout = QVBoxLayout(dialog)
    layout.addWidget(QLabel(title))
    bar = QProgressBar()
    bar.setRange(0,0)
    layout.addWidget(bar)
    job = dialog.job = Job()
    job.error,job.work = None,work
    job.finished.connect(dialog.accept)
    job.start()
    dialog.exec()
    job.wait()
    dialog.deleteLater()
    if job.error:
        raise job.error
    return job.result


def report(parent, stats, name):
    def value(key):
        n = stats[key]
        return "—" if n is None else f"{n:.2f}"
    QMessageBox.information(parent,"Livelli • "+name,
        f"Volume integrato    {value('integrated_lufs')} LUFS\n"
        f"Picco reale    {value('true_peak_dbtp')} dBTP\n"
        f"Picco campionato    {value('peak_dbfs')} dBFS\n"
        f"Livello RMS    {value('rms_dbfs')} dBFS\n"
        f"Campioni oltre 0 dBFS    {stats['samples_above_zero_dbfs']}")


def energy(data):
    n = 4096
    if len(data)<n:
        data = np.pad(data,((0,n-len(data)),(0,0)))
    windows = data[:len(data)//n*n].reshape(-1,n,data.shape[1])
    power = np.mean(abs(np.fft.rfft(windows*np.hanning(n)[None,:,None],axis=1))**2,axis=(0,2))
    bounds = np.geomspace(2,n//2,151).astype(int)
    return np.array([10*np.log10(1e-14+power[a:max(a+1,b)].mean()/(n/4)**2) for a,b in zip(bounds,bounds[1:])])


class Spectrum(QWidget):
    def __init__(self,data):
        super().__init__()
        self.setFixedHeight(112)
        self.before = energy(data)
        self.after = None

    def paintEvent(self,event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(),QColor("#0c131d"))
        w,h = self.width()-36,self.height()-22
        for frac,label in ((.0,"20 Hz"),(.23,"100"),(.56,"1 kHz"),(.89,"10 kHz"),(1,"20 kHz")):
            x = int(10+frac*(w-20))
            p.setPen(QColor("#263749"))
            p.drawLine(x,0,x,h)
            p.setPen(QColor("#adc2d7"))
            p.drawText(x,h+16,label)
        for series,color in ((self.before,"#879eb8"),(self.after,"#56e2c0")):
            if series is None:
                continue
            path = QPainterPath()
            for i,level in enumerate(series):
                point = QPointF(10+(w-20)*i/(len(series)-1),float(np.clip(-level*h/90,1,h)))
                if i:
                    path.lineTo(point)
                else:
                    path.moveTo(point)
            p.setPen(QPen(QColor(color),1.7))
            p.drawPath(path)
        p.end()


class AudioPanel(QDialog):
    def __init__(self,editor):
        super().__init__(editor)
        self.editor = editor
        s = editor.project
        t = s.tracks[editor.view.index]
        self.track = s.lane_number(t)
        self.start = t.start
        self.original = t.fx.copy()
        self.watch = Monitor(t.lane,self.original)
        self.loading = True
        self.setWindowTitle("Suono della traccia • Litti Garage Studio")
        self.setStyleSheet(STYLE)
        self.setMinimumWidth(840)
        body = QVBoxLayout(self)
        body.setSpacing(7)
        body.setContentsMargins(16,12,16,12)
        heading = QHBoxLayout()
        body.addLayout(heading)
        title = QLabel(f"{self.track:02d}    {t.name[:45]}")
        title.setTextFormat(Qt.PlainText)
        title.setObjectName("brand")
        heading.addWidget(title)
        heading.addStretch()
        self.timer_label = QLabel()
        self.timer_label.setObjectName("clock")
        heading.addWidget(self.timer_label)

        tools = QHBoxLayout()
        body.addLayout(tools)
        self.transport = self.button(tools,"▶  Play",editor.toggle)
        self.transport.setFixedWidth(97)
        self.restart = self.button(tools,"|◀  Regione",self.restart_section)
        self.loop = self.button(tools,"↻  Loop",self.toggle_loop)
        self.loop.setCheckable(True)
        self.loop.setObjectName("loop")
        self.loop.setToolTip(editor.loop_button.toolTip())
        QShortcut(QKeySequence("L"),self,activated=self.toggle_loop)
        tools.addSpacing(10)
        self.mode = QButtonGroup(self)
        self.mix = self.button(tools,"Mix",self.publish)
        self.solo = self.button(tools,"Solo traccia",self.publish)
        for b in (self.mix,self.solo):
            b.setCheckable(True)
            self.mode.addButton(b)
        self.mix.setChecked(True)
        self.bypass = self.button(tools,"Bypass",self.publish)
        self.bypass.setObjectName("bypass")
        self.bypass.setCheckable(True)
        self.bypass.setToolTip("Ascolta senza effetti sulla traccia selezionata")
        tools.addStretch()
        self.button(tools,"Ripristina valori",lambda:self.load(self.original))
        QShortcut(QKeySequence("Space"),self,activated=editor.toggle)

        self.seekbar = QSlider(Qt.Horizontal)
        self.seekbar.setRange(0,s.duration)
        self.seekbar.setValue(editor.position)
        self.seekbar.sliderMoved.connect(editor.seek)
        self.seekbar.setToolTip("Posizione nel progetto")
        body.addWidget(self.seekbar)
        offset = editor.position-t.start
        if not 0<=offset<t.length:
            offset = 0
        first = t.trim+min(offset,max(0,t.length-2*RATE))
        self.dry = s.audio[t.source][first:min(t.trim+t.length,first+RATE*2)]
        self.graph = Spectrum(self.dry)
        self.graph.setFixedHeight(94)
        body.addWidget(self.graph)
        self.status = QLabel()
        self.status.setObjectName("meter")
        body.addWidget(self.status)
        self.tabs = QTabWidget()
        body.addWidget(self.tabs)
        self.fields = {}
        sound = self.page("Equalizzatore e dinamica","Profilo traccia",PRESETS)
        space = self.page("Riverbero ed eco","Ambiente",SPACES)
        keys = list(PARAMS)
        self.controls(sound,"EQUALIZZATORE",keys[:8])
        self.controls(sound,"PULIZIA E DINAMICA",keys[8:17])
        self.controls(space,"RIVERBERO",SPACE_KEYS[:3])
        self.controls(space,"ECO",SPACE_KEYS[3:])
        info = QLabel("Solo traccia e Bypass valgono durante l’ascolto. Applica conferma le regolazioni su tutte le regioni della traccia.")
        body.addWidget(info)
        bottom = QHBoxLayout()
        body.addLayout(bottom)
        self.state = QLabel()
        self.state.setObjectName("section")
        bottom.addWidget(self.state,1)
        self.button(bottom,"Annulla",self.reject)
        self.button(bottom,"Applica",self.apply).setObjectName("primary")
        self.timer = QTimer(self)
        self.timer.setInterval(110)
        self.timer.timeout.connect(self.refresh)
        self.finished.connect(self.finish)
        self.load(self.original)
        self.refresh()
        self.timer.start()

    def button(self,layout,name,callback):
        button = QPushButton(name)
        button.setAutoDefault(False)
        button.clicked.connect(lambda _:callback())
        layout.addWidget(button)
        return button

    def page(self, title, caption, presets):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(14,8,14,8)
        row = QHBoxLayout()
        row.addWidget(QLabel(caption))
        combo = QComboBox()
        combo.addItems(["Scegli…",*presets])
        combo.setMinimumWidth(194)
        def activate(index):
            if index:
                self.load(presets[combo.itemText(index)],space=presets is SPACES)
                combo.setCurrentIndex(0)
        combo.activated.connect(activate)
        row.addWidget(combo)
        row.addStretch()
        if presets is SPACES:
            row.addWidget(QLabel("Ritardo a tempo"))
            for name,beats in (("1/4",1),("1/8",.5),("1/16",.25)):
                ms = round(60000*beats/self.editor.project.bpm)
                b = self.button(row,name,lambda v=ms:self.fields["delay_ms"].setValue(v))
                b.setEnabled(30<=ms<=1000)
                b.setToolTip(f"{ms} ms")
        else:
            row.addWidget(QLabel("Il profilo mantiene riverbero ed eco. Limite a 0 dB disattivato."))
        layout.addLayout(row)
        columns = QHBoxLayout()
        columns.setSpacing(24)
        layout.addLayout(columns)
        if presets is SPACES:
            tip = QLabel("Per sentire l’effetto alza Riverbero o Eco. La durata regola la coda della stanza. "
                         "Lo smorzamento attenua gli acuti nelle riflessioni. Ripetizioni regola quanto segnale rientra nell’eco.")
            tip.setWordWrap(True)
            layout.addWidget(tip)
            layout.addStretch()
        self.tabs.addTab(page,title)
        return columns

    def controls(self,columns,group,keys):
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(3)
        grid.setAlignment(Qt.AlignTop)
        columns.addLayout(grid,1)
        label = QLabel(group)
        label.setObjectName("section")
        grid.addWidget(label,0,0,1,3)
        for i,k in enumerate(keys,1):
            title,low,high,default,step,unit = PARAMS[k]
            slider = QSlider(Qt.Horizontal)
            slider.setRange(round(low/step),round(high/step))
            slider.setMinimumWidth(120)
            field = QDoubleSpinBox()
            field.setRange(low,high)
            field.setDecimals(1 if step<1 else 0)
            field.setSingleStep(step)
            field.setSuffix(" "+unit)
            field.setFixedWidth(100)
            if k in ("gate","highpass","deess","denoise","ratio","echo","reverb"):
                field.setSpecialValueText("Off")
            slider.valueChanged.connect(lambda value,f=field,d=step:f.setValue(value*d))
            field.valueChanged.connect(lambda value,b=slider,d=step:self.sync(b,value,d))
            self.fields[k] = field
            grid.addWidget(QLabel(title),i,0)
            grid.addWidget(slider,i,1)
            grid.addWidget(field,i,2)

    def sync(self,slider,value,step):
        slider.blockSignals(True)
        slider.setValue(round(value/step))
        slider.blockSignals(False)
        if not self.loading:
            self.publish()

    def load(self, settings, space=None):
        self.loading = True
        for k,f in self.fields.items():
            if space is None or (k in SPACE_KEYS)==space:
                f.setValue(settings.get(k,DEFAULTS[k]))
        self.loading = False
        self.publish()

    def settings(self):
        return checked({k:f.value() for k,f in self.fields.items()})

    def publish(self):
        self.watch = replace(self.watch,values=self.settings(),solo=self.solo.isChecked(),
                             bypass=self.bypass.isChecked())
        self.editor.monitor = self.watch
        self.pending = True

    def preview(self):
        return process(self.dry,self.watch.values)

    def restart_section(self):
        if self.editor.active_loop:
            self.editor.rewind()
        else:
            self.editor.seek(self.start)

    def toggle_loop(self):
        self.editor.toggle_loop()
        self.refresh()

    def refresh(self):
        e = self.editor
        active = e.stream is not None
        loop = e.active_loop
        self.loop.setChecked(bool(loop))
        self.restart.setText("|◀  Inizio loop" if loop else "|◀  Regione")
        self.timer_label.setText(clock(e.position))
        self.transport.setText("Ⅱ  Pausa" if active else "▶  Play")
        if not self.seekbar.isSliderDown():
            low,high = (loop[0],loop[1]-1) if loop else (0,e.play_length())
            self.seekbar.setRange(low,high)
            self.seekbar.setToolTip("Posizione nel loop" if loop else "Posizione nel progetto")
            self.seekbar.setValue(e.position)
        mode = "SOLO TRACCIA" if self.watch.solo else "MIX"
        if not self.watch.solo:
            t = e.project.tracks[e.view.index]
            if t.mute or (not t.solo and any(c.solo for c in e.project.tracks)):
                mode += "  •  Traccia esclusa dal mix"
        detail = f"  •  Loop  {clock(loop[0])} → {clock(loop[1])}" if loop else ""
        self.state.setText(mode + ("  •  BYPASS" if self.watch.bypass else "  •  Effetti attivi") + detail)
        if active:
            samples = self.watch.samples.copy()
            if not samples:
                return
            before,after = (np.concatenate(part) for part in zip(*samples))
            status = "IN ASCOLTO"
            self.pending = True
        elif self.pending:
            before,after = self.dry,self.preview()
            status = "ANTEPRIMA"
            self.pending = False
        else:
            return
        self.graph.before = energy(before)
        self.graph.after = energy(after)
        self.graph.update()
        def peak(x):
            val = db(float(np.max(abs(x))))
            return "—" if val is None else f"{val:.1f} dBFS"
        self.status.setText(f"{status}     Grigio · Ingresso  {peak(before)}       Verde · Effetti  {peak(after)}")

    def finish(self,*_):
        self.timer.stop()
        self.editor.monitor = None

    def apply(self):
        e = self.editor
        values = self.settings()
        if values!=self.original:
            e.checkpoint("Effetti della traccia")
            e.project.set_fx(self.track,values,reset=True)
            e.view.span = max(e.view.span,e.project.duration)
            e.bars()
            e.changed()
        self.accept()
