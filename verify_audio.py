"""Regressione audio su un progetto misto con almeno una regione audio lunga 10 secondi."""
from pathlib import Path
import tempfile
import sys
import numpy as np
from studio import Session, RATE
from dsp import process, PRESETS


def verify(path):
    s = Session(path)
    region = next(i for i,t in enumerate(s.tracks,1)
                  if s.sources[t.source].audio and t.length >= 10*RATE and not t.clip_mute)
    target = s.tracks[region-1]
    lane = s.lane_number(target)
    other = next(i for i in range(1,len(s.lanes())+1) if i!=lane)
    data = s.separation_input(region)
    start = min(int(np.argmax(np.abs(data))//data.shape[1]), len(data)-1)
    first = min(max(0,start-2*RATE),len(data)-5*RATE)
    snippet = data[first:first+5*RATE]
    for name,preset in PRESETS.items():
        result = process(snippet,preset)
        assert np.isfinite(result).all() and result.shape==snippet.shape
        if not preset:
            assert np.array_equal(snippet,result)
    reduced = process(snippet,{"denoise":6})
    channel = np.argmax(abs(snippet).max(axis=0))
    corr = np.fft.irfft(np.fft.rfft(reduced[:,channel])*np.conj(np.fft.rfft(snippet[:,channel])))
    assert np.argmax(corr)==0
    pos = target.start+first
    before = s.mix(pos,5*RATE,lane)
    control = s.mix(pos,5*RATE,other)
    s.split(region,target.start+target.length//2)
    s.set_fx(lane,dict(bass=5,mid=-2,treble=3))
    assert np.array_equal(s.mix(pos,5*RATE,other),control)
    assert not np.array_equal(s.mix(pos,5*RATE,lane),before)
    assert s.tracks[region-1].fx==s.tracks[region].fx
    with tempfile.TemporaryDirectory() as work:
        out = Path(work)/"Effetti.band"
        s.save(out)
        reopened = Session(out)
        index = reopened.first_region(lane)
        assert reopened.tracks[index-1].fx==s.tracks[region-1].fx
        print("Effetti, isolamento, durata, ritardo e riapertura OK")


if __name__=="__main__":
    verify(sys.argv[1])
