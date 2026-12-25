"""Ingressi simulati con estratti locali. Non apre il microfono o gli altoparlanti."""
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import numpy as np
import soundfile as sf
os.environ["QT_QPA_PLATFORM"]="offscreen"
from PySide6.QtWidgets import QApplication,QMessageBox
from PySide6.QtCore import QSettings
from editor import Editor
from track_panel import TrackPanel
from studio import Session, RATE, PPQ
from recording import Capture,record_for
from media import midi_input

DEVICE = dict(id=1,name="Prova",api="Test",channels=2,rate=48000)


class Stream:
    def __init__(self,**options):
        self.callback = options["callback"]
        self.active = False

    def start(self):
        self.active = True

    def close(self):
        self.active = False


def verify(audio,mixed,folder):
    w = Editor()
    w.settings = QSettings(str(folder/"prefs.ini"),QSettings.IniFormat)
    w.error = lambda exc: sys.exit(str(exc))
    w.show()
    w.open(audio)
    w.seek(RATE*10)
    pcm = w.project.mix(w.position,48000)
    assert np.max(abs(pcm))>0
    before = w.snapshot("Nuova")
    d = TrackPanel(w)
    d.name.setText("Voce")
    d.submit()
    w.commit_track(before,d.project,d.result_index)
    lane = w.selected_track()
    assert len(w.project.lanes())==lane and w.project.tracks[-1].empty
    w.grab()
    timing = SimpleNamespace(currentTime=0,inputBufferAdcTime=0,outputBufferDacTime=0)
    status = SimpleNamespace(input_overflow=False,output_underflow=False)
    for k in range(2):
        before = w.snapshot("Registra")
        d = TrackPanel(w,"record")
        d.folder.setText(str(folder))
        d.dest.setCurrentIndex(1)
        assert d.dest.currentData()==lane
        d.channel.setCurrentIndex(k)
        d.submit()
        cap = d.capture
        assert cap and cap.inputs.active
        buf = np.empty((512,2),"f")
        try:
            cap.output.callback(buf,512,timing,status)
            assert np.array_equal(buf,w.project.mix(w.position,512).clip(-1,1))
            cap.inputs.callback(pcm,len(pcm),timing,status)
            d.tick()
            d.submit()
        finally:
            cap.close()
        assert cap.path.exists() and not cap.inputs and d.result_index is not None
        original,sr = sf.read(cap.path,dtype="float32")
        assert sr==RATE and np.array_equal(original,pcm[:,k])
        w.commit_track(before,d.project,d.result_index)
        assert len(w.project.lanes()[lane-1])==k+1
        assert w.project.tracks[-1].start==10*RATE
        w.undo()
        w.redo()
        assert len(w.project.lanes()[lane-1])==k+1
    w.project.save(folder/"Voice.band")
    saved = Session(folder/"Voice.band")
    assert len(saved.lanes()[-1])==2
    for i,t in enumerate(saved.lanes()[-1]):
        assert np.allclose(saved.audio[t.source][:,0],pcm[:,i],atol=2e-7)
    with patch.object(QMessageBox,"question",return_value=QMessageBox.Yes):
        w.drop_track()
        assert len(w.project.lanes())==lane-1
        w.undo()
        assert len(w.project.lanes()[-1])==2
    assert len(list(folder.glob("*.wav")))==2
    w.dirty = False
    w.new()
    d = TrackPanel(w)
    d.submit()
    w.commit_track(w.snapshot("Nuova"),d.project,d.result_index)
    with patch.object(QMessageBox,"question",return_value=QMessageBox.Yes):
        w.drop_track()
        assert not w.project
        w.undo()
        assert w.project.tracks[0].empty
        w.redo()
        assert not w.project
    w.close()
    print("GUI, ingressi mono, mix, sovrapposizioni, riapertura, annulla e ripristina OK")

    def send(stream):
        stream.active = True
        stream.callback(pcm,len(pcm),timing,status)
    p = Session()
    with patch.object(Stream,"start",send),patch("recording.input_format",return_value=(48000,2)):
        # Il primo pacchetto arriva dopo l'avvio del flusso.
        def deliver(cap):
            if cap.frames==0:
                cap.receive(pcm,len(pcm),timing,status)
        with patch.object(Capture,"check",deliver):
            result = record_for(p,"stereo",1,.25,folder)
    assert sf.info(result["file"]).frames==12000 and p.audio[0].shape==(11025,2)
    print("CLI, stereo 48 kHz, conversione a 44,1 kHz OK")

    s = Session(mixed)
    notes = s.notes(1)[:5]
    assert notes
    unit = 60/(s.bpm*PPQ)
    events = []
    for pos,dur,pitch,velocity in notes:
        events.extend([(pos*unit,(153,pitch,velocity)),((pos+dur)*unit,(137,pitch,0))])
    events.sort()
    cap = Capture(s,2*RATE,"drums",DEVICE,9,folder,False)
    cap.origin = 10
    for when,msg in events:
        with patch("recording.perf_counter",return_value=cap.origin+when):
            cap.note((msg,0))
    with patch("recording.perf_counter",return_value=cap.origin+events[-1][0]+.1):
        index = cap.finish("Batteria")
    assert s.notes(index+1)==notes
    assert list(next(midi_input(cap.path,s.bpm)).notes)==notes
    s.new_track("midi","Strumento",0,4,0)
    s.new_track("mono","Ingresso")
    s.save(folder/"MIDI.band")
    check = Session(folder/"MIDI.band")
    assert check.notes(index+1)==notes
    assert check.track_type(check.tracks[-2])=="midi" and check.tracks[-1].empty
    print("MIDI, canale, note, file MID e nuova versione .band OK")


if __name__=="__main__":
    app = QApplication([])
    with tempfile.TemporaryDirectory() as work, patch("recording.inputs",return_value=[DEVICE]), \
            patch("track_panel.inputs",return_value=[DEVICE]),patch("recording.sd.InputStream",Stream), \
            patch("recording.sd.OutputStream",Stream),patch("recording.input_format",return_value=(RATE,2)), \
            patch.object(QMessageBox,"warning",side_effect=AssertionError):
        verify(Path(sys.argv[1]),Path(sys.argv[2]),Path(work))
