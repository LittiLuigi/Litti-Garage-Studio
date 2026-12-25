"""Test senza emissione sonora. --device apre il dispositivo predefinito e gli invia zeri."""
import os
import sys
import tempfile
from pathlib import Path
import numpy as np
os.environ["QT_QPA_PLATFORM"]="offscreen"
from PySide6.QtCore import QSettings, QTimer, Qt
from PySide6.QtWidgets import QApplication
from editor import Editor, STYLE
from audio_panel import AudioPanel
from studio import Session, RATE
from mixer import Mixer, Monitor
from dsp import SPACES, process


def verify(path):
    s = Session(path)
    region = next(i for i,t in enumerate(s.tracks) if s.sources[t.source].audio and t.length>RATE*15)
    clip = s.tracks[region]
    track = s.lane_number(clip)
    start = clip.start+RATE*10
    s.edit(region+1,mute=False,solo=False)
    m = Mixer()
    ref = m.render(s,start,512,track)
    assert np.max(np.abs(ref))>0
    data = np.ascontiguousarray(s.mix(start,4*RATE,track))
    for preset in SPACES.values():
        result = process(data,preset)
        assert np.isfinite(result).all()
        if preset:
            assert not np.array_equal(data,result)
    echo = process(data,dict(echo=50,delay_ms=100,feedback=0))
    assert np.array_equal(echo[:4410],data[:4410])
    assert np.allclose(echo[4410:],data[4410:]+.5*data[:-4410])
    m = Mixer()
    watch = Monitor(clip.lane,dict(mid=5,echo=20,reverb=20),solo=True)
    solo = m.render(s,start,512,monitor=watch)
    assert not np.array_equal(solo,ref)
    bypass = Monitor(clip.lane,watch.values,solo=True,bypass=True)
    out = m.render(s,start+512,512,monitor=bypass)
    assert np.array_equal(out[256:],s.mix(start+768,256,track))
    mix = Monitor(clip.lane,watch.values,bypass=True)
    out = m.render(s,start+1024,512,monitor=mix)
    assert np.array_equal(out[256:],s.mix(start+1280,256))
    for t in s.tracks:
        t.length = min(t.length,12*RATE)
        t.start = 0
    s.set_fx(track,dict(echo=40,reverb=25,delay_ms=200,feedback=30))
    assert s.duration>12*RATE
    ref = s.mix(0,s.duration)
    assert np.max(np.abs(ref[12*RATE:]))>0
    engine = Mixer()
    chunks = [engine.render(s,i,min(512,s.duration-i)) for i in range(0,s.duration,512)]
    assert np.array_equal(np.concatenate(chunks),ref)
    print("Solo, mix, bypass, ritardo, riverbero, code e continuità del rendering OK")
    return region,start


def device(path,region,start,loop=None):
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    with tempfile.TemporaryDirectory() as work:
        w = Editor()
        w.settings = QSettings(str(Path(work)/"test.ini"),QSettings.IniFormat)
        errors = []
        w.error = errors.append
        w.show()
        w.open(path)
        w.view.index = region
        w.inspect()
        w.seek(start)
        if loop:
            w.set_loop(*loop)
        callback = w.audio_callback
        events = []
        def silent(data,frames,timing,status):
            try:
                callback(data,frames,timing,status)
                events.append((w.position,float(np.max(abs(data)))))
            finally:
                data.fill(0)
        w.audio_callback = silent
        w.toggle()
        stream = w.stream
        assert stream and stream.active,errors
        timer = QTimer()
        timer.setInterval(60)
        positions = []
        def change():
            panel = app.activeModalWidget()
            if not isinstance(panel,AudioPanel):
                return
            i = len(positions)
            positions.append(w.position)
            if w.stream is not stream or not stream.active:
                errors.append("Stream interrotto")
            if loop and (w.active_loop!=loop or not panel.loop.isChecked()):
                errors.append("Loop interrotto")
            panel.fields["mid"].setValue((i%24)-12)
            panel.fields["reverb"].setValue(i%37)
            panel.fields["echo"].setValue(i%23)
            panel.fields["delay_ms"].setValue(120+5*i)
            if i==8:
                panel.solo.click()
            if i==16:
                panel.bypass.click()
            if i==22:
                panel.bypass.click()
            if i==30:
                panel.mix.click()
            if i==38:
                timer.stop()
                panel.apply()
        timer.timeout.connect(change)
        timer.start()
        w.effects()
        assert w.stream is stream and stream.active and w.monitor is None
        before = w.project.tracks[region].fx.copy()
        def cancel():
            d = app.activeModalWidget()
            d.fields["bass"].setValue(9)
            d.reject()
        QTimer.singleShot(280,cancel)
        w.effects()
        assert w.project.tracks[region].fx==before
        assert w.stream is stream and stream.active and w.monitor is None
        w.pause()
        assert not errors,errors
        if loop:
            a,b = loop
            assert w.active_loop==loop
            assert all(p==a+((i+1)*512)%(b-a) for i,(p,_) in enumerate(events))
            cycles = len(events)*512//(b-a)
            assert cycles>=4
            print("Giri completi",cycles)
        else:
            assert all(b-a==512 for (a,_),(b,_) in zip(events,events[1:]))
            assert max(positions)-min(positions)>RATE
        assert max(x for _,x in events)>0
        print("Blocchi",len(events),"variazioni",len(positions),"underflow",w.underruns)
        assert not w.underruns
        w.dirty = False
        w.close()


if __name__=="__main__":
    path = Path(sys.argv[1])
    selected,position = verify(path)
    if "--device" in sys.argv:
        device(path,selected,position)
