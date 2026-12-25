"""Loop di ascolto. Usa progetti locali senza effetti, con una regione audio lunga almeno 15 s."""
import sys
import tempfile
from pathlib import Path
import numpy as np
from verify_live import device, QApplication, QSettings, Qt, Editor, STYLE, AudioPanel, Mixer, Monitor, RATE, process
from PySide6.QtCore import QPoint
from PySide6.QtTest import QTest
from editor import open_arguments
from timeline import LEFT
from mixer import input_block


def blocks(s, region, start):
    clip = s.tracks[region]
    for width in (1,39,512,513,4709,17641):
        a,b = start,start+width
        for isolate in (None,s.lane_number(clip)):
            m = Mixer()
            pos = b-1
            expected = s.mix(a,width,isolate)
            for i in range(80):
                block = m.render(s,pos,512,isolate,loop=(a,b))
                assert np.array_equal(block,expected[(pos-a+np.arange(512))%width])
                pos = a+(pos-a+512)%width
                assert m.cursor==pos

    # L'eco attraversa più giri. Confronta con il segnale ripetuto e filtrato in una passata.
    m = Mixer()
    watch = Monitor(clip.lane,dict(mid=4,echo=33,delay_ms=120,reverb=20),solo=True)
    raw = input_block(s,s.lanes()[s.lane_number(clip)-1],start,2345)
    assert np.max(abs(raw))>0
    reference = process(raw[np.arange(512*72)%len(raw)],watch.values)
    for i in range(72):
        m.render(s,start if i==0 else m.cursor,512,monitor=watch,loop=(start,start+len(raw)))
        assert np.array_equal(watch.samples[-1][1],reference[i*512:(i+1)*512])


def check(path):
    w = Editor()
    errors = []
    w.error = errors.append
    with tempfile.TemporaryDirectory() as work:
        w.settings = QSettings(str(Path(work)/"loop.ini"),QSettings.IniFormat)
        w.show()
        open_arguments(w,[path,"--loop","1.5","3"])
        assert not errors and w.active_loop==(RATE*3//2,RATE*3)
        w.activateWindow()
        v = w.view
        v.setFocus()
        QApplication.processEvents()
        s = w.project
        region = next(i for i,t in enumerate(s.tracks) if s.sources[t.source].audio and t.length>15*RATE)
        start = s.tracks[region].start+10*RATE
        blocks(s,region,start)
        def drag(x,y):
            QTest.mousePress(v,Qt.LeftButton,pos=QPoint(x,18))
            QTest.mouseMove(v,QPoint(y,18))
            assert v.preview_range
            QTest.mouseRelease(v,Qt.LeftButton,pos=QPoint(y,18))

        w.clear_loop()
        x,y = LEFT+70,LEFT+210
        drag(y,x)
        assert w.active_loop==(v.position(x),v.position(y))
        drag(x,x+30)
        drag(y,y-15)
        assert w.active_loop==(v.position(x+30),v.position(y-15))
        a,b = w.active_loop
        assert w.position==a
        QTest.keyClick(v,Qt.Key_L)
        assert not w.active_loop and v.loop_range==(a,b)
        QTest.keyClick(v,Qt.Key_L)
        assert w.active_loop==(a,b)
        w.seek(b-1)
        w.stop()
        assert w.position==a
        QTest.mouseClick(v,Qt.LeftButton,pos=QPoint(y+50,16))
        assert not w.active_loop and w.position==v.position(y+50)
        w.snap.click()
        drag(x,y)
        assert w.active_loop==tuple(v.snap_frame(v.position(p)) for p in (x,y))
        w.view.index = region
        w.inspect()
        panel = AudioPanel(w)
        panel.loop.click()
        assert not w.active_loop
        panel.loop.click()
        a,b = w.active_loop
        assert (panel.seekbar.minimum(),panel.seekbar.maximum())==(a,b-1)
        panel.solo.click()
        assert w.monitor.solo
        panel.mix.click()
        assert not w.monitor.solo and w.active_loop==(a,b)
        panel.reject()
        w.set_loop(s.duration-101,s.duration)
        w.audio_callback(np.empty((512,2),dtype="f"),512,None,None)
        assert w.position==s.duration-101+512%101
        assert not w.dirty and not w.undo_stack
        w.menus.clear_loop.trigger()
        w.loop_button.click()
        t = s.tracks[region]
        assert w.active_loop==(t.start,t.start+t.length)
        w.new()
        assert not w.active_loop and not v.loop_range
        w.close()
        print(path.name,"righello, griglia, estremi, solo, mix e continuità effetti OK")
        return region,start


if __name__=="__main__":
    app = QApplication([])
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    for arg in sys.argv[1:]:
        if arg!="--device":
            path = Path(arg)
            region,start = check(path)
            if "--device" in sys.argv:
                device(path,region,start,(start,start+17641))
