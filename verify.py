"""Collaudo locale su un progetto .band fornito dall'utente, in sola lettura."""
from pathlib import Path
import tempfile
import sys
import numpy as np
import soundfile as sf

from garage import read_band, RATE
from studio import Session
from media import BITRATES, RATES


def verify(project_path):
    project = Session(project_path)
    lane_count = len(project.lanes())
    before = len(project.tracks)
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        # Una divisione da sola deve mantenere campioni e numero di tracce.
        for number in range(before,0,-1):
            t = project.tracks[number-1]
            if t.length < 2 or t.fade_in or t.fade_out:
                continue
            frame = t.start+t.length//2
            reference = project.mix(max(0,frame-256),512)
            project.split(number,frame)
            assert np.array_equal(reference,project.mix(max(0,frame-256),512))
        assert len(project.lanes()) == lane_count
        project.edit(1,clip_gain=-3)
        project.save(root/"Cut.band")
        native,_,_ = read_band(project.path)
        assert len(native)==len(project.tracks)
        reopened = Session(project.path)
        assert len(reopened.lanes())==lane_count
        assert reopened.tracks[0].clip_gain==-3
        reopened.save(root/"Again.band")
        if any(not s.audio for s in native):
            reopened.export(root/"Parts.mid")
            midi = Session()
            midi.add([root/"Parts.mid"])
            assert any(s.notes for s in midi.sources)
        print(project_path, lane_count, "tracce,",len(native),"regioni native")
        audio = next((a for s,a in zip(project.sources,project.audio) if s.audio),None)
        if audio is None:
            return
        sf.write(root/"test.wav",audio[:RATE],RATE,subtype="PCM_24")
        short = Session()
        short.add([root/"test.wav"])
        for br in BITRATES:
            short.export(root/"check.mp3",bitrate=br)
            assert sf.info(root/"check.mp3").samplerate==RATE
        for hz in RATES:
            for depth in (16,24,32):
                short.export(root/"check.wav",rate=hz,bits=depth)
                f = sf.info(root/"check.wav")
                assert f.samplerate==hz and f.subtype=={16:"PCM_16",24:"PCM_24",32:"FLOAT"}[depth]
        short.add([root/"check.mp3"])
        short.split(1,short.tracks[0].length//2)
        short.stems(root/"stems","wav",bits=24)
        assert len(list((root/"stems").glob("*.wav")))==2
        print("MP3, WAV e tracce separate verificati")


if __name__=="__main__":
    if len(sys.argv)<2:
        sys.exit("Uso: python verify.py brano.band [altro.band ...]")
    for path in sys.argv[1:]:
        verify(path)
