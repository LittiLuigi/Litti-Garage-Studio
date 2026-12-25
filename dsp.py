"""Parametri condivisi da interfaccia, CLI, Python e MCP. Audio float a 44,1 kHz."""
import math
import ctypes
from functools import lru_cache
from pathlib import Path
import re
import subprocess
import tempfile

import numpy as np
import soundfile as sf
from imageio_ffmpeg import get_ffmpeg_exe
from garage import RATE

# titolo, minimo, massimo, default, passo, unità
PARAMS = {
    "bass": ("Bassi", -15,15,0,.5,"dB"),
    "mid": ("Medi", -15,15,0,.5,"dB"),
    "treble": ("Alti", -15,15,0,.5,"dB"),
    "bass_hz": ("Frequenza bassi",40,400,120,5,"Hz"),
    "mid_hz": ("Centro medi",200,8000,1600,25,"Hz"),
    "mid_q": ("Selettività medi",.3,6,1,.1,"Q"),
    "treble_hz": ("Frequenza alti",3000,16000,8000,100,"Hz"),
    "highpass": ("Passa-alto",0,300,0,5,"Hz"),
    "denoise": ("Riduzione rumore",0,24,0,1,"dB"),
    "deess": ("Riduzione sibilanti",0,100,0,1,"%"),
    "gate": ("Soglia gate",-80,-20,-80,1,"dB"),
    "threshold": ("Soglia compressore",-50,0,-18,1,"dB"),
    "ratio": ("Rapporto",1,12,1,.5,"×"),
    "attack": ("Attacco",1,150,15,1,"ms"),
    "release": ("Rilascio",20,800,160,5,"ms"),
    "output": ("Guadagno uscita",-18,18,0,.5,"dB"),
    "limiter": ("Limite picchi",-12,0,0,.5,"dB"),
    "reverb": ("Riverbero",0,100,0,1,"%"),
    "decay": ("Durata",.2,6,1.6,.1,"s"),
    "damping": ("Smorzamento acuti",0,95,42,1,"%"),
    "echo": ("Eco",0,100,0,1,"%"),
    "delay_ms": ("Ritardo",30,1000,320,1,"ms"),
    "feedback": ("Ripetizioni",0,80,30,1,"%"),
}
DEFAULTS = {k:v[3] for k,v in PARAMS.items()}
PRESETS = {
    "Neutro": {},
    "Voce parlata": dict(highpass=80,mid=2,mid_hz=2600,treble=1,deess=20,ratio=2.5,output=2,limiter=-1),
    "Dialogo con rumore": dict(highpass=95,denoise=7,gate=-50,mid=2.5,mid_hz=2200,ratio=3,threshold=-22,output=3,limiter=-2),
    "Voce calda": dict(highpass=65,bass=2,mid=-1.5,mid_hz=450,treble=1,ratio=2,limiter=-1),
    "Chitarra acustica": dict(highpass=70,mid=-2,mid_hz=350,treble=2,ratio=1.5),
    "Musica sotto la voce": dict(mid=-3,mid_hz=2000,mid_q=.7,output=-8),
}

# Le ambientazioni modificano solo riverbero ed eco.
SPACES = {
    "Senza ambiente": {},
    "Stanza piccola": dict(reverb=19,decay=.55,damping=58),
    "Sala da concerto": dict(reverb=25,decay=2.6,damping=35),
    "Cattedrale": dict(reverb=34,decay=4.8,damping=29),
    "Eco breve": dict(echo=24,delay_ms=95,feedback=7),
    "Eco a nastro": dict(echo=24,delay_ms=360,feedback=39,reverb=10,decay=1.2,damping=58),
    "Eco lungo": dict(echo=31,delay_ms=580,feedback=48),
}
SPACE_KEYS = ("reverb","decay","damping","echo","delay_ms","feedback")


def checked(values):
    if not isinstance(values,dict) or set(values)-PARAMS.keys():
        raise ValueError("Parametri audio sconosciuti")
    out = {}
    for key,value in values.items():
        name,low,high,default,_,_ = PARAMS[key]
        if type(value) not in (int,float) or not low<=value<=high:
            raise ValueError(f"{name} richiede un valore fra {low} e {high}")
        if value!=default:
            out[key] = value
    return out


_lib = ctypes.CDLL(str(Path(__file__).with_name("lgs_audio.dll")))
_lib.lgs_process.argtypes = [ctypes.c_void_p,ctypes.c_void_p,ctypes.c_int,ctypes.POINTER(ctypes.c_double)]
_lib.lgs_process.restype = None
_STATE_SIZE = _lib.lgs_size()
_Params = ctypes.c_double * _lib.lgs_count()


def biquad(kind, hz, gain=0, q=math.sqrt(.5)):
    """Coefficienti normalizzati delle sezioni EQ secondo il W3C Audio EQ Cookbook."""
    if not hz or (kind!="hp" and not gain):
        return [1,0,0,0,0]
    w = 2*math.pi*hz/RATE
    c,alpha = math.cos(w),math.sin(w)/(2*q)
    a = 10**(gain/40)
    if kind=="hp":
        b0,b1,b2 = (1+c)/2,-1-c,(1+c)/2
        a0,a1,a2 = 1+alpha,-2*c,1-alpha
    elif kind=="mid":
        b0,b1,b2 = 1+alpha*a,-2*c,1-alpha*a
        a0,a1,a2 = 1+alpha/a,-2*c,1-alpha/a
    else:
        d = 1 if kind=="bass" else -1
        u,v,t = a+1,a-1,2*math.sqrt(a)*alpha
        b0,b1,b2 = a*(u-d*v*c+t),2*a*(d*v-u*c),a*(u-d*v*c-t)
        a0,a1,a2 = u+d*v*c+t,-2*(d*v+u*c),u+d*v*c-t
    return [x/a0 for x in (b0,b1,b2,a1,a2)]


@lru_cache(maxsize=256)
def coefficients(items):
    v = DEFAULTS | checked(dict(items))
    gains = biquad("hp",v["highpass"])
    gains += biquad("bass",v["bass_hz"],v["bass"])
    gains += biquad("mid",v["mid_hz"],v["mid"],v["mid_q"])
    gains += biquad("treble",v["treble_hz"],v["treble"])
    delays = (1061,1193,1327,1493,1627,1789,2017,2311)
    gains.extend(10**(-3*n/(v["decay"]*RATE)) for n in delays)
    gains.extend([v["damping"]/100,v["reverb"]/100,round(v["delay_ms"]*RATE/1000),
                  v["feedback"]/100,v["echo"]/100,1-10**(-v["denoise"]/20),
                  10**(v["gate"]/20) if v["gate"]>-80 else 0,v["deess"]/100,
                  10**(v["threshold"]/20),1-1/v["ratio"],
                  1-math.exp(-1000/(RATE*v["attack"])),1-math.exp(-1000/(RATE*v["release"])),
                  10**(v["output"]/20),10**(v["limiter"]/20) if v["limiter"]<0 else 128])
    if len(gains)!=_lib.lgs_count():
        raise RuntimeError("Versione del motore audio non compatibile")
    return _Params(*gains)


def tail(values):
    seconds = values.get("decay",1.6) if values.get("reverb") else 0
    if values.get("echo"):
        fb = values.get("feedback",30)/100
        repeats = math.ceil(math.log(.001)/math.log(fb)) if fb else 1
        seconds = max(seconds,repeats*values.get("delay_ms",320)/1000)
    return math.ceil(seconds*RATE)


class Processor:
    def __init__(self):
        self.state = ctypes.create_string_buffer(_STATE_SIZE)

    def reset(self):
        ctypes.memset(self.state,0,_STATE_SIZE)

    def run(self, stereo, values):
        if stereo.dtype!=np.float32 or stereo.ndim!=2 or stereo.shape[1]!=2 or not (
                stereo.flags.c_contiguous and stereo.flags.writeable):
            raise ValueError("Il processore richiede un blocco stereo float32")
        _lib.lgs_process(self.state,stereo.ctypes.data,len(stereo),coefficients(tuple(values.items())))


def process(data, values):
    """Elabora una sorgente di prova, con lo stesso percorso della timeline."""
    if not checked(values):
        return data
    mono = data.shape[1]==1
    out = np.array(np.repeat(data,2,axis=1) if mono else data,dtype="f",order="C",copy=True)
    Processor().run(out,values)
    return out[:,:1] if mono else out


def db(value):
    return round(20*math.log10(value),3) if value>0 else None


def measure(project, track=None):
    """Picchi campionati, RMS e misure EBU R128 sul segnale effettivamente esportato."""
    if track is not None and not 1<=track<=len(project.lanes()):
        raise ValueError("Traccia non valida")
    peak = energy = clipped = 0
    with tempfile.TemporaryDirectory() as work:
        path = Path(work)/"check.wav"
        with sf.SoundFile(path,"w",RATE,2,subtype="FLOAT") as f:
            for pos in range(0,project.duration,65536):
                block = project.mix(pos,min(65536,project.duration-pos),track)
                peak = max(peak,float(np.max(np.abs(block))))
                energy += np.square(block,dtype=np.float64).sum()
                clipped += int(np.count_nonzero(np.abs(block)>1))
                f.write(block)
        proc = subprocess.run([get_ffmpeg_exe(),"-hide_banner","-nostdin","-nostats","-i",str(path),
            "-af","ebur128=peak=true:framelog=verbose","-f","null","-"], capture_output=True,
            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        report = proc.stderr.decode("utf8","replace").split("Summary:")[-1]
    def match(pattern):
        m = re.search(pattern,report)
        return float(m[1]) if m else None
    lufs = match(r"I:\s+(-?[\d.]+) LUFS")
    if proc.returncode or lufs is None:
        raise ValueError("Analisi EBU R128 non disponibile")
    return dict(peak_dbfs=db(peak),rms_dbfs=db(math.sqrt(energy/(2*project.duration))),
                samples_above_zero_dbfs=clipped,integrated_lufs=lufs if lufs>-70 else None,
                true_peak_dbtp=match(r"Peak:\s+(-?[\d.]+) dBFS"))
