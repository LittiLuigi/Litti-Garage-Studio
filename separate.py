"""Separazione facoltativa con il modello HTDemucs locale in un processo indipendente."""
from pathlib import Path
import hashlib
import os
import subprocess
import sys
import tempfile

import numpy as np
import soundfile as sf
from garage import RATE

CHECKSUM = "8726e21a993978c7ba086d3872e7608d7d5bfca646ca4aca459ffda844faa8b4"
PARTS = {"vocals":"Voce", "drums":"Batteria", "bass":"Basso", "other":"Altri strumenti"}
WORKER = """
from pathlib import Path
import sys
sys.path.insert(0,sys.argv[1])
import torch
from scipy.io import wavfile
from demucs.pretrained import get_model
from demucs.apply import apply_model

from fractions import Fraction
import numpy as np
from demucs.htdemucs import HTDemucs
from numpy.core.multiarray import scalar
allowed = [Fraction,HTDemucs,np.dtype,(scalar,"numpy.core.multiarray.scalar"),
           type(np.dtype("float64")),type(np.dtype("float32")),type(np.dtype("int64"))]
with torch.serialization.safe_globals(allowed):
    model = get_model("955717e8",repo=Path(sys.argv[2]))
rate, data = wavfile.read("input.wav")
if rate != model.samplerate or data.shape[1]!=2:
    raise ValueError("Formato audio non valido")
device = "cuda" if torch.cuda.is_available() else "cpu"
model.to(device)
x = torch.from_numpy(data.T.copy())
ref = x.mean(0)
mean, scale = ref.mean(), ref.std()
if not torch.isfinite(scale) or scale < 1e-8:
    raise ValueError("Segnale insufficiente per la separazione")
with torch.inference_mode():
    y = apply_model(model, ((x-mean)/scale)[None], device=device,
                    shifts=0, overlap=.25, split=True)[0].cpu()*scale+mean
for source, stem in zip(model.sources, y):
    wavfile.write(source+".wav", rate, stem.T.contiguous().numpy())
print(device)
"""


def runtime():
    tools = Path.home()/"tools"
    python = Path(os.environ.get("LGS_DEMUCS_PYTHON",tools/"voice-studio/backend/venv/Scripts/python.exe"))
    base = Path(os.environ.get("LGS_DEMUCS_HOME",tools/"demucs"))
    weights = base/"models/hub/checkpoints/955717e8-8726e21a.th"
    if not python.is_absolute() or not base.is_absolute() or not python.is_file() or not weights.is_file():
        raise ValueError("Demucs locale assente. Controlla LGS_DEMUCS_PYTHON e LGS_DEMUCS_HOME nella guida.")
    return python,base,weights


def run_worker(command,work,env):
    # Il runtime Python di Demucs deve caricare le proprie DLL, inclusa python3xx.dll.
    frozen = sys.platform=="win32" and getattr(sys,"frozen",False)
    if frozen:
        import ctypes
        bundle = os.path.normcase(sys._MEIPASS)
        env["PATH"] = os.pathsep.join(p for p in env.get("PATH","").split(os.pathsep)
                                     if not os.path.normcase(p).startswith(bundle))
        kernel = ctypes.WinDLL("kernel32",use_last_error=True)
        if not kernel.SetDllDirectoryW(None):
            raise ctypes.WinError(ctypes.get_last_error())
    try:
        proc = subprocess.Popen(command,cwd=work,env=env,stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                                creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    finally:
        if frozen:
            kernel.SetDllDirectoryW(ctypes.c_wchar_p(sys._MEIPASS))
    with proc:
        try:
            stdout,stderr = proc.communicate(timeout=1800)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate()
            raise ValueError("Separazione interrotta dopo 30 minuti. Prova con una regione più breve.")
    return subprocess.CompletedProcess(command,proc.returncode,stdout,stderr)


def separate(data):
    python,base,weights = runtime()
    with weights.open("rb") as f:
        if hashlib.file_digest(f,"sha256").hexdigest()!=CHECKSUM:
            raise ValueError("Il modello locale HTDemucs non corrisponde alla versione verificata.")
    if data.shape[1]==1:
        data = np.repeat(data,2,axis=1)
    if len(data)<RATE or not np.isfinite(data).all():
        raise ValueError("Seleziona almeno un secondo di audio valido.")
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        sf.write(root/"input.wav",data,RATE,subtype="FLOAT")
        env = {k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","_PYI","_MEI"))}
        env["TORCH_HOME"] = str(base/"models")
        proc = run_worker([python,"-I","-B","-c",WORKER,str(base/"lib"),str(weights.parent)],
                          root,env)
        if proc.returncode:
            raise ValueError("Separazione non riuscita. "+proc.stderr.decode("utf8","replace")[-600:])
        results = {}
        for file,name in PARTS.items():
            samples,rate = sf.read(root/(file+".wav"),dtype="float32",always_2d=True)
            if rate!=RATE or samples.shape!=data.shape or not np.isfinite(samples).all():
                raise ValueError("Durata o dati delle parti incoerenti.")
            results[name] = samples
        return results,proc.stdout.decode("utf8","replace").strip().splitlines()[-1]
