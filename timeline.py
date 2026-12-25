"""Timeline, forma d'onda e controlli diretti."""
from math import ceil
import numpy as np
from PySide6.QtCore import Qt, QRectF, QPointF, Signal
from PySide6.QtGui import QPainter, QFont, QColor, QPen, QPainterPath, QLinearGradient, QCursor, QPixmap
from PySide6.QtWidgets import QWidget
from garage import RATE, PPQ

MINT = "#5ce1c3"
LIGHT = "#e7edf5"
MUTED = "#92a1b5"
HEADER = 34
LEFT = 278
AUDIO = ["#5eacff", "#9994ff", "#56c6e8", "#be92fc"]
MIDI = "#51d5aa"


def color(source):
    return AUDIO[(source.number-1) % len(AUDIO)] if source.audio else MIDI


def clock(frame):
    ms = round(1000*frame/RATE)
    return "%02d:%02d.%03d" % (ms//60000, ms//1000 % 60, ms % 1000)


def box(p, x, y, w, h, bg, radius=0):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(bg))
    p.drawRoundedRect(QRectF(x, y, w, h), radius, radius)


def label(p, x, y, w, h, text, size=12, ink=LIGHT, bold=False, align=Qt.AlignLeft):
    font = QFont("Segoe UI")
    font.setPixelSize(size)
    font.setWeight(QFont.DemiBold if bold else QFont.Normal)
    p.setFont(font)
    p.setPen(QColor(ink))
    text = p.fontMetrics().elidedText(text, Qt.ElideRight, max(0, int(w)))
    p.drawText(QRectF(x, y, w, h), Qt.AlignVCenter | align, text)


def scissors():
    icon = QPixmap(32, 32)
    icon.fill(Qt.transparent)
    p = QPainter(icon)
    p.setRenderHint(QPainter.Antialiasing)
    for ink, width in [("#081018", 4), ("#ffda88", 2)]:
        p.setPen(QPen(QColor(ink), width))
        p.drawLine(4, 2, 4, 29)
        p.drawLine(6, 9, 21, 20)
        p.drawLine(6, 22, 21, 11)
        for y in (9, 22):
            p.drawEllipse(QPointF(24, y), 4, 4)
    p.end()
    return QCursor(icon, 4, 15)


class Timeline(QWidget):
    changed = Signal()
    selected = Signal()
    begin = Signal(str)
    cut = Signal()
    context = Signal()
    seek = Signal(int)
    loopSelected = Signal(int, int)
    resized = Signal()
    scroll = Signal(int)
    snap = False

    def __init__(self):
        super().__init__()
        self.session = None
        self.index = 0
        self.cursor = 0
        self.zoom = 1
        self.left = self.top = 0
        self.drag = None
        self.loop_range = self.preview_range = None
        self.loop_enabled = False
        self.blade = scissors()
        self.cutting = False
        self.guide = None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMinimumSize(680, 240)

    def load(self, session):
        self.drag = self.guide = None
        self.preview_range = None
        self.session = session
        self.index = self.cursor = self.left = self.top = 0
        self.zoom = 1
        self.span = self.visible_duration()
        self.peaks = []
        for source, audio in zip(session.sources, session.audio):
            if source.audio:
                block = 256
                n = len(audio)//block
                values = np.abs(audio[:n*block].reshape(n,block*audio.shape[1])).max(axis=1)
                self.peaks.append(np.append(values, np.abs(audio[n*block:]).max(initial=0)))
            else:
                self.peaks.append(None)
        self.update()

    @property
    def row(self):
        count = len(self.session.lanes()) if self.session else 4
        return min(126, max(60, (self.height()-HEADER)//count))

    @property
    def scale(self):
        return (self.width()-LEFT-28)*self.zoom/self.span

    def visible_duration(self):
        return max(self.session.duration,10*RATE if all(t.empty for t in self.session.tracks) else 1)

    def fit(self):
        self.span = self.visible_duration()
        self.left = 0
        self.zoom = 1
        self.resized.emit()
        self.update()

    def resizeEvent(self, event):
        self.resized.emit()

    def x(self, frame):
        return LEFT + (frame-self.left)*self.scale

    def position(self, x):
        return max(0, round((x-LEFT)/self.scale+self.left))

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#12171f"))
        if not self.session:
            label(p, 0, self.height()/2-50, self.width(), 40, "Apri un progetto per iniziare", 23, LIGHT, True, Qt.AlignCenter)
            label(p, 0, self.height()/2, self.width(), 26, "Trascina qui una cartella .band o una sessione .litti", 14, MUTED, False, Qt.AlignCenter)
            return
        bar = 240*RATE/self.session.bpm
        step = 1
        while step*bar*self.scale < 52:
            step *= 2
        w = self.width()
        box(p, 0, 0, w, HEADER, "#222934")
        label(p, 17, 0, LEFT-20, HEADER, "TRACCE   /   "+str(len(self.session.lanes())), 11, MUTED, True)
        region = self.preview_range or self.loop_range
        if region:
            ink = "#ffda79" if self.preview_range or self.loop_enabled else MUTED
            label(p, 112, 0, LEFT-125, HEADER, "LOOP   "+clock(region[1]-region[0]), 11, ink, True, Qt.AlignRight)
        else:
            label(p, 100, 0, LEFT-113, HEADER, "Trascina per il loop  →", 11, MUTED, False, Qt.AlignRight)
        p.save()
        p.setClipRect(LEFT, 0, w-LEFT, self.height())
        for i in range(int(self.left/bar)//step*step, int(self.position(w)/bar)+1, step):
            x = self.x(i*bar)
            box(p, x, 0, 1, self.height(), "#2c3643")
            label(p, x+5, 0, 48, HEADER-3, str(i+1), 11, "#b0bfd0", True)
            for fraction in (.25, .5, .75):
                box(p, x+fraction*bar*self.scale*step, HEADER-6, 1, 6, "#49596a")
        p.restore()
        p.setClipRect(0, HEADER, w, self.height()-HEADER)
        solo = any(t.solo for t in self.session.tracks)
        for i, group in enumerate(self.session.lanes()):
            y = HEADER + i*self.row-self.top
            if y+self.row < HEADER or y > self.height():
                continue
            t = group[0]
            s = self.session.sources[t.source]
            accent = color(s)
            active = self.session.tracks[self.index].lane == t.lane
            if active:
                box(p, LEFT, y, w-LEFT, self.row, "#1a273545")
            self.draw_header(p, t, s, y, accent, active)
            for clip in sorted(group, key=lambda c: c is self.session.tracks[self.index]):
                if clip.empty and self.session.sources[clip.source].audio:
                    label(p, LEFT+18, y, w-LEFT-32, self.row, "Traccia vuota    ·    Registra o importa audio",12,MUTED)
                    continue
                p.save()
                p.setClipRect(QRectF(LEFT, max(HEADER, y), w-LEFT, self.row))
                if clip.mute or clip.clip_mute or (solo and not clip.solo):
                    p.setOpacity(.36)
                source = self.session.sources[clip.source]
                self.draw_clip(p, clip, source, y+5, self.row-10, color(source),
                               clip is self.session.tracks[self.index])
                p.restore()
            box(p, 0, y+self.row-1, w, 1, "#0b1118")
        if region:
            p.setClipRect(LEFT, 0, w-LEFT, self.height())
            a,b = map(self.x,region)
            active = self.preview_range or self.loop_enabled
            box(p, a, 0, b-a, HEADER, "#36ffcf55" if active else "#173c5268")
            box(p, a, HEADER-5, b-a, 5, ink)
            if active:
                box(p, a, HEADER, b-a, self.height()-HEADER, "#14ffd260")
            for edge in (a,b):
                box(p, edge-3, HEADER-14, 6, 14, ink, 2)
                if active:
                    box(p, edge, HEADER, 1, self.height()-HEADER, "#99ffda79")
        p.setClipping(False)
        if self.guide:
            frame, lane = self.guide
            gx = self.x(frame)
            gy = HEADER + lane*self.row - self.top
            if gx >= LEFT:
                box(p, gx, max(HEADER, gy), 1.5, min(self.row, gy+self.row-HEADER), "#ffda88")
                label(p, min(w-90,gx+8), max(HEADER,gy)+3, 86, 20, clock(frame), 12, "#ffda88", True)
        x = self.x(self.cursor)
        if LEFT <= x <= w:
            box(p, x, 8, 1.5, self.height(), "#ffb65c")
            p.setBrush(QColor("#ffb65c"))
            p.drawPolygon([QPointF(x-6, 1), QPointF(x+7, 1), QPointF(x+7, 11),
                           QPointF(x+1, 17), QPointF(x-6, 11)])

    def draw_header(self, p, t, s, y, accent, active):
        box(p, 0, y, LEFT, self.row, "#303b4b" if active else "#202732")
        box(p, 0, y, 4, self.row, accent if active else "#303b47")
        mid = y+self.row/2
        box(p, 14, mid-19, 38, 38, "#151d29", 9)
        if s.audio:
            for j, height in enumerate([6, 14, 23, 10, 17, 8]):
                box(p, 22+j*4, mid-height/2, 2.4, height, accent, 1)
        else:
            for j in range(9):
                box(p, 23+7*(j%3), mid-10+7*(j//3), 5, 5, accent if j in (0, 2, 4, 6, 7) else "#435961", 1)
        label(p, 64, mid-28, 197, 24, t.name, 13, LIGHT, True)
        for x, text, on, shade in [(64, "M", t.mute, "#ffae6c"), (95, "S", t.solo, "#f3d366")]:
            box(p, x, mid+3, 26, 22, shade if on else "#101721", 5)
            label(p, x, mid+3, 26, 22, text, 11, "#181c22" if on else "#cdd6e2", True, Qt.AlignCenter)
        value = (t.gain+60)/72
        box(p, 135, mid+12, 72, 4, "#111823", 2)
        box(p, 135, mid+12, 72*value, 4, accent, 2)
        box(p, 130+72*value, mid+9, 10, 10, LIGHT, 5)
        label(p, 214, mid+1, 51, 24, "%+.1f" % t.gain, 11, "#bfcede", True, Qt.AlignRight)

    def draw_clip(self, p, t, source, y, h, accent, active):
        x, width = self.x(t.start), max(2, t.length*self.scale)
        if x > self.width() or x+width < LEFT:
            return
        rect = QRectF(x+1, y, width-1, h)
        shade = QLinearGradient(0, y, 0, y+h)
        shade.setColorAt(0, QColor(accent).darker(166))
        shade.setColorAt(1, QColor(accent).darker(248))
        p.setBrush(shade)
        p.setPen(QPen(QColor(LIGHT if active else accent), 1.4 if active else .8))
        p.drawRoundedRect(rect, 6, 6)
        p.save()
        p.setClipRect(rect.adjusted(1, 1, -1, -1), Qt.IntersectClip)
        start = max(x, LEFT)
        title = {"mono":"MONO","stereo":"STEREO","drums":"BATTERIA","midi":"MIDI"}[self.session.track_type(t)]+"    "+source.name
        label(p, start+9, y+1, width-14, 19, title, 10, "#f3f8ff", True)
        mid = y+(h+18)/2
        if source.audio:
            peaks = self.peaks[t.source]
            xs = np.arange(int(start), min(self.width(), int(x+width)+1))
            if len(xs):
                indices = np.clip(((xs-x)/self.scale+t.trim).astype(int)//256, 0, len(peaks)-1)
                end = min(len(peaks), indices[-1]+ceil(1/self.scale/256))
                values = np.maximum.reduceat(peaks[:end], indices)
                heights = np.maximum(0.65, np.minimum(values, 1)**.78*(h-26)*.5)
                path = QPainterPath()
                path.moveTo(xs[0], mid)
                for col, height in zip(xs, heights):
                    path.lineTo(float(col), mid-height)
                for col, height in zip(xs[::-1], heights[::-1]):
                    path.lineTo(float(col), mid+height)
                p.fillPath(path, QColor("#cfeaff"))
        else:
            for tick, duration, pitch, velocity in source.notes:
                if tick >= source.ticks:
                    continue
                unit = RATE*60/(PPQ*self.session.bpm)
                px = self.x(t.start+tick*unit-t.trim)
                if LEFT-24 < px < self.width():
                    box(p, px, mid+5-velocity/12, max(2, duration*unit*self.scale), 5, "#a2ffe2", 1)
        if active:
            for edge in (x+3,x+width-6):
                box(p,edge,mid-10,3,20,LIGHT,1.5)
        p.setPen(QPen(QColor("#ffe3a2"),1.6))
        if t.fade_in:
            p.drawLine(QPointF(x,y+h),QPointF(x+t.fade_in*self.scale,y+4))
        if t.fade_out:
            p.drawLine(QPointF(x+width-t.fade_out*self.scale,y+4),QPointF(x+width,y+h))
        p.restore()

    def wheelEvent(self, event):
        self.scroll.emit(-event.angleDelta().y()//2)

    def hit(self, x, y):
        if not self.session or y < HEADER:
            return None, None, "seek" if self.session and x >= LEFT else "empty"
        i = int((y-HEADER+self.top)//self.row)
        groups = self.session.lanes()
        if not 0 <= i < len(groups):
            return None, None, "seek" if x >= LEFT else "empty"
        group = groups[i]
        current = self.session.tracks[self.index]
        t = current if current.lane == group[0].lane else group[0]
        local = y-HEADER+self.top-i*self.row
        if x < LEFT:
            if 0 <= local-self.row/2 <= 28:
                if 63 <= x <= 122:
                    return i, t, "mute" if x < 93 else "solo"
                if 128 <= x <= 214:
                    return i, t, "gain"
            return i, t, "empty"
        if 5 <= local <= self.row-5:
            for c in sorted(reversed(group), key=lambda c: c is not current):
                if c.empty and self.session.sources[c.source].audio:
                    continue
                left, right = self.x(c.start), self.x(c.start+c.length)
                if left <= x < right:
                    if self.cutting:
                        return i, c, "cut"
                    edge = min(7, (right-left)/3)
                    return i, c, "left" if x-left < edge else "right" if right-x < edge else "clip"
        return i, t, "seek"

    def snap_frame(self, frame):
        if self.snap and self.session:
            grid = RATE*60/(self.session.bpm*4)
            return round(round(frame/grid)*grid)
        return frame

    def hover(self, pos):
        i, _, kind = self.hit(pos.x(), pos.y())
        cursors = {"left": Qt.SizeHorCursor, "right": Qt.SizeHorCursor,
                   "clip": Qt.OpenHandCursor, "cut": self.blade, "seek": Qt.IBeamCursor,
                   "gain": Qt.SizeHorCursor, "mute": Qt.PointingHandCursor, "solo": Qt.PointingHandCursor}
        self.setCursor(cursors.get(kind, Qt.ArrowCursor))
        if self.session and pos.y()<HEADER and pos.x()>=LEFT:
            edge = self.loop_anchor(pos.x()) is not None
            self.setCursor(Qt.SizeHorCursor if edge else Qt.CrossCursor)
        guide = (self.snap_frame(self.position(pos.x())), i) if kind == "cut" else None
        if self.guide != guide:
            self.guide = guide
            self.update()

    def leaveEvent(self, event):
        self.guide = None
        self.update()

    def loop_anchor(self, x):
        if self.loop_range:
            a,b = self.loop_range
            left,right = abs(x-self.x(a)),abs(x-self.x(b))
            if min(left,right)<=6:
                return b if left<right else a
        return None

    def loop_frame(self, x):
        frame = self.position(max(LEFT,x))
        end = self.session.duration
        return end if frame>=end else min(end,self.snap_frame(frame))

    def mousePressEvent(self, event):
        if not self.session or event.button() not in (Qt.LeftButton, Qt.RightButton):
            return
        x, y = event.position().toTuple()
        _, t, kind = self.hit(x, y)
        if t is not None:
            self.index = next(n for n, clip in enumerate(self.session.tracks) if clip is t)
            self.selected.emit()
        if event.button() == Qt.RightButton:
            if kind in ("clip", "left", "right", "cut"):
                self.seek.emit(self.position(x))
                self.context.emit()
            return
        if kind in ("mute","solo"):
            self.begin.emit("Silenzia traccia" if kind=="mute" else "Solo")
            self.session.edit(self.index+1, **{kind: not getattr(t,kind)})
            self.changed.emit()
        elif kind == "gain":
            self.begin.emit("Volume traccia")
            self.drag = ("gain",)
            self.mouseMoveEvent(event)
        elif kind == "cut":
            self.seek.emit(self.position(x))
            self.cut.emit()
        elif kind in ("clip", "left", "right"):
            self.drag = (kind, x, t.start, t.trim, t.length)
            self.seek.emit(self.position(x))
        elif kind == "seek" and y<HEADER:
            anchor = self.loop_anchor(x)
            self.drag = ("ruler", x, self.loop_frame(x) if anchor is None else anchor)
        elif kind == "seek":
            self.drag = ("seek",)
            self.seek.emit(self.position(x))
        self.update()

    def mouseMoveEvent(self, event):
        if not self.session:
            return
        x = event.position().x()
        if self.drag is None:
            self.hover(event.position())
            return
        kind = self.drag[0]
        if kind == "ruler":
            _,origin,anchor = self.drag
            end = self.loop_frame(x)
            self.preview_range = tuple(sorted((anchor,end))) if abs(x-origin)>=4 and end!=anchor else None
            self.update()
            return
        if kind == "seek":
            self.seek.emit(self.position(x))
            return
        t = self.session.tracks[self.index]
        if kind == "gain":
            self.session.edit(self.index+1, gain=round(min(12, max(-60, x-195)), 1))
        else:
            if kind in ("clip","left","right"):
                if abs(x-self.drag[1]) < 4:
                    return
                self.begin.emit("Sposta regione" if kind == "clip" else "Rifila regione")
                self.setCursor(Qt.ClosedHandCursor if kind == "clip" else Qt.SizeHorCursor)
                self.drag = ("drag-"+kind, *self.drag[1:])
            kind, origin, start, trim, length = self.drag
            delta = round((x-origin)/self.scale)
            if self.snap:
                step = RATE*60/(self.session.bpm*4)
                edge = start+length if kind=="drag-right" else start
                delta = round(round((edge+delta)/step)*step)-edge
            if kind=="drag-left":
                delta = max(-min(trim,start), min(delta,length-max(1,t.fade_in,t.fade_out)))
                t.start, t.trim, t.length = start+delta, trim+delta, length-delta
            elif kind=="drag-right":
                limit = self.session.sources[t.source].frames-trim
                t.length = max(1,t.fade_in,t.fade_out,min(length+delta,limit))
            else:
                t.start = max(0, min(RATE*7200-length,start+delta))
        self.changed.emit()

    def mouseReleaseEvent(self, event):
        if self.drag and self.drag[0]=="ruler":
            self.mouseMoveEvent(event)
            if self.preview_range:
                self.loopSelected.emit(*self.preview_range)
            elif abs(event.position().x()-self.drag[1])<4:
                self.seek.emit(self.position(event.position().x()))
            self.preview_range = None
        if self.drag and self.drag[0].startswith("drag-"):
            self.session.tracks[self.index].start = min(self.session.tracks[self.index].start,
                                                       RATE*7200-self.session.tracks[self.index].length)
            self.span = max(self.span, self.session.duration)
            self.resized.emit()
            self.changed.emit()
        self.drag = None
        self.hover(event.position())
        self.update()
