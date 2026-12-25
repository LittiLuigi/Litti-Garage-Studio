"""API Python e comandi di Litti Garage Studio. L'unità di tempo interna è il frame PCM."""
from dataclasses import dataclass, asdict, replace, field
from functools import lru_cache
from pathlib import Path
import argparse
import json
import time
import os
import tempfile

import numpy as np
import soundfile as sf
import dsp
from mixer import Mixer, duration
from garage import read_band, integer, RATE, PPQ, Source
from media import audio_input, midi_input, midi_output, convert, clipped_notes, midi_length


@lru_cache(maxsize=16)
def windows_samples(program):
    """Campioni del banco percussioni locale GM. Nessun campione incluso nell'app."""
    bank = (Path(os.environ.get("WINDIR", "C:/Windows"))/"System32/drivers/gm.dls").read_bytes()
    pool = bank.index(b"wvpl")+4
    table = bank.index(b"ptbl")+16
    cursor = bank.index(b"insh")
    while integer(bank, cursor+12) != (0x80000000 if program < 0 else 0) or integer(bank, cursor+16) != max(0, program):
        cursor = bank.index(b"insh", cursor+4)
    end = cursor+28+integer(bank, cursor+24)
    samples = {}
    while (cursor := bank.find(b"rgnh", cursor+4, end)) >= 0:
        note = integer(bank, cursor+8, 2)
        link = integer(bank, bank.index(b"wlnk", cursor, end)+16)
        wave = pool+integer(bank, table+link*4)
        limit = wave+8+integer(bank, wave+4)
        fmt = bank.index(b"fmt ", wave, limit)+8
        data = bank.index(b"data", fmt, limit)+8
        if integer(bank, fmt, 4) != 65537 or integer(bank, fmt+14, 2) != 16:
            continue
        pcm = np.frombuffer(bank, "<i2", integer(bank, data-4)//2, data)
        root = note if program < 0 else integer(bank, cursor+32, 2)
        for key in range(note, integer(bank, cursor+10, 2)+1):
            ratio = RATE/integer(bank, fmt+4)*2**((root-key)/12)
            samples[key] = np.interp(np.arange(0, len(pcm), 1/ratio), np.arange(len(pcm)), pcm).astype("f")/32768
    return samples


def decode(source, bpm, warnings):
    if source.frames <= 0 or source.frames > RATE*3600:
        raise ValueError("Durata di regione non supportata")
    if source.audio:
        with sf.SoundFile(source.audio) as f:
            if f.samplerate != RATE or f.channels not in (1, 2) or source.offset+source.frames > len(f):
                raise ValueError("Formato o durata incoerente: "+source.name)
            f.seek(source.offset)
            audio = f.read(source.frames, dtype="float32", always_2d=True)
            if len(audio) != source.frames:
                raise ValueError("Lettura incompleta: "+source.name)
            return audio
    audio = np.zeros((source.frames, 1), dtype="f")
    try:
        samples = windows_samples(-1 if source.channel == 9 else source.program)
    except (OSError, ValueError, IndexError):
        samples = {}
    for tick, length, pitch, velocity in source.notes:
        if tick >= source.ticks:
            continue
        if pitch not in samples:
            warnings.add("Campione GM assente per la nota "+str(pitch))
            continue
        start = round(tick*60*RATE/(PPQ*bpm))
        sample = samples[pitch][:source.frames-start]
        if source.channel != 9:
            sample = sample[:round(length*60*RATE/(PPQ*bpm))].copy()
            fade = min(220, len(sample))
            if fade:
                sample[-fade:] *= np.linspace(1, 0, fade)
        audio[start:start+len(sample), 0] += sample*(velocity/127)
    return audio


@dataclass
class Track:
    source: int
    name: str
    start: int
    length: int
    trim: int = 0
    gain: float = 0.0
    pan: float = 0.0
    mute: bool = False
    solo: bool = False
    lane: int = 0
    fade_in: int = 0
    fade_out: int = 0
    clip_gain: float = 0.0
    clip_mute: bool = False
    fx: dict = field(default_factory=dict)
    empty: bool = False


def safe_output(path, suffix):
    path = Path(path).resolve()
    if path.suffix.lower() != suffix or any(p.suffix.lower() == ".band" for p in path.parents):
        raise ValueError("Scegli un file "+suffix+" esterno al pacchetto .band")
    return path


def atomic(path, write):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
    try:
        write(temp)
        # Windows può trattenere brevemente il file dopo una lettura.
        for delay in (0, .05, .15, .35, .7):
            time.sleep(delay)
            try:
                os.replace(temp, path)
                break
            except PermissionError:
                if delay == .7:
                    raise
    finally:
        temp.unlink(missing_ok=True)


class Session:
    def __init__(self, path=None):
        self.warnings = set()
        self.path = self.folder = None
        self.sources, self.audio, self.tracks = [], [], []
        self._offline = Mixer()
        self._signature = None
        self.bpm = 120.0
        if not path:
            return
        path = Path(path).resolve()
        saved = path.suffix.lower() == ".litti"
        doc = json.loads(path.read_text(encoding="utf-8-sig")) if saved else None
        self.path = path
        self.folder = (path.parent/doc["band"]).resolve() if saved else path
        self.sources, self.bpm, self.digest = read_band(self.folder)
        self.warnings = set()
        if saved:
            if doc["version"] != 1 or doc["digest"] != self.digest:
                raise ValueError("Versione della sessione o progetto di origine cambiato")
            self.tracks = [Track(**row) for row in doc["tracks"]]
        else:
            self.tracks = [Track(i, s.name, s.start, s.frames, lane=s.number) for i, s in enumerate(self.sources)]
            settings = self.folder/"Resources"/"LGS.json"
            if settings.exists():
                mix = json.loads(settings.read_text(encoding="utf-8"))
                if mix["digest"] == self.digest:
                    for t, state in zip(self.tracks, mix["regions"], strict=True):
                        for key in ("name","gain","pan","mute","solo","fade_in","fade_out","clip_gain","clip_mute"):
                            setattr(t, key, state[key])
                        self.sources[t.source].program = state.get("program",0)
                        self.sources[t.source].channel = state.get("channel",self.sources[t.source].channel)
                        t.empty = bool(state.get("empty",False))
                        t.fx = dsp.checked(state.get("fx",{}))
        for n, t in enumerate(self.tracks, 1):
            if not t.lane:
                t.lane = n
        self.validate()
        self.audio = [decode(s, self.bpm, self.warnings) for s in self.sources]

    @property
    def duration(self):
        return duration(self.tracks)

    def lanes(self):
        groups = {}
        for clip in self.tracks:
            groups.setdefault(clip.lane, []).append(clip)
        return list(groups.values())

    def lane_number(self, clip):
        return next(i for i, group in enumerate(self.lanes(), 1) if group[0].lane == clip.lane)

    def add(self, paths, frame=0):
        batch = []
        for path in map(Path, paths):
            if path.suffix.lower() in (".mid", ".midi"):
                for src in midi_input(path, self.bpm):
                    batch.append((src, decode(src, self.bpm, self.warnings)))
            else:
                data = audio_input(path)
                src = Source(0, path.stem, 0, 0, len(data), audio=path.resolve(), imported=True)
                batch.append((src, data))
        if not batch or frame < 0 or any(not len(a) or len(a)>RATE*3600 for _,a in batch):
            raise ValueError("File vuoto o troppo lungo")
        lane = max((t.lane for t in self.tracks), default=0)
        for src, data in batch:
            lane += 1
            src.number = lane
            self.tracks.append(Track(len(self.sources), src.name, frame, src.frames, lane=lane))
            self.sources.append(src)
            self.audio.append(data)

    def track_type(self, clip):
        source = self.sources[clip.source]
        if source.audio:
            return "mono" if self.audio[clip.source].shape[1]==1 else "stereo"
        return "drums" if source.channel==9 else "midi"

    def insert_take(self, source, data, frame, track=None, empty=False):
        """Aggiunge una regione. Una traccia vuota viene riempita al primo utilizzo."""
        if not (0 < source.frames <= RATE*3600 and len(data)==source.frames
                and data.ndim==2 and data.shape[1] in (1,2) and 0<=frame<=RATE*7200-len(data)):
            raise ValueError("Durata, canali o posizione della registrazione non validi")
        lane = max((t.lane for t in self.tracks),default=0)+1
        index = len(self.tracks)
        replace_blank = False
        if track is not None:
            base = self.tracks[self.first_region(track)-1]
            if bool(source.audio)!=bool(self.sources[base.source].audio):
                raise ValueError("Seleziona una traccia dello stesso tipo")
            lane = base.lane
            index = max(i for i,t in enumerate(self.tracks) if t.lane==lane)+1
            replace_blank = base.empty and sum(t.lane==lane for t in self.tracks)==1
            if replace_blank:
                index -= 1
            take = Track(len(self.sources),base.name,frame,source.frames,lane=lane,
                         gain=base.gain,pan=base.pan,mute=base.mute,solo=base.solo,fx=base.fx.copy())
        else:
            take = Track(len(self.sources),source.name,frame,source.frames,lane=lane,empty=empty)
        source = replace(source,number=lane,imported=True)
        self.tracks[index:index+int(replace_blank)] = [take]
        self.sources.append(source)
        self.audio.append(data)
        return index

    def new_track(self, kind, name, frame=0, bars=4, program=0):
        name = name.strip()
        if not name or kind not in ("mono","stereo","midi","drums"):
            raise ValueError("Indica il nome e il tipo di traccia")
        if kind in ("mono","stereo"):
            # Segnaposto tecnico minimo per il formato basato sulle regioni.
            src = Source(0,name,0,0,1,audio=Path("Vuota.wav"))
            return self.insert_take(src,np.zeros((1,1 if kind=="mono" else 2),"f"),0,empty=True)
        if not 1<=bars<=128 or not 0<=program<=127:
            raise ValueError("Scegli da 1 a 128 battute e uno strumento da 0 a 127")
        ticks = bars*4*PPQ
        frames = round(ticks*60*RATE/(self.bpm*PPQ))
        src = Source(0,name,0,0,frames,ticks=ticks,program=program,channel=9 if kind=="drums" else 0)
        return self.insert_take(src,np.zeros((frames,1),"f"),frame,empty=True)

    def remove_track(self, track):
        lane = self.tracks[self.first_region(track)-1].lane
        self.tracks[:] = [t for t in self.tracks if t.lane!=lane]

    def attach_audio(self, path, frame, track=None, name=None):
        path = Path(path).resolve()
        data = audio_input(path)
        if track is not None:
            kind = self.track_type(self.tracks[self.first_region(track)-1])
            if kind=="mono" and data.shape[1]==2:
                data = data.mean(axis=1,keepdims=True)
            if kind=="stereo" and data.shape[1]==1:
                data = np.repeat(data,2,axis=1)
        src = Source(0,name or path.stem,0,0,len(data),audio=path)
        return self.insert_take(src,data,frame,track)

    def change_type(self, track, kind, program=0):
        first = self.tracks[self.first_region(track)-1]
        audio = bool(self.sources[first.source].audio)
        if kind not in (("mono","stereo") if audio else ("midi","drums")) or not 0<=program<=127:
            raise ValueError("La conversione fra audio e MIDI richiede una nuova traccia")
        changed = {}
        for i,t in enumerate(self.tracks):
            if t.lane!=first.lane:
                continue
            if t.source not in changed:
                src = self.sources[t.source]
                if audio:
                    data = self.audio[t.source]
                    if self.track_type(t)==kind:
                        continue
                    data = data.mean(axis=1,keepdims=True) if kind=="mono" else np.repeat(data,2,axis=1)
                    src = replace(src,imported=True,offset=0)
                else:
                    channel = 9 if kind=="drums" else (0 if src.channel==9 else src.channel)
                    src = replace(src,channel=channel,program=program,modified=True)
                    data = decode(src,self.bpm,self.warnings)
                changed[t.source] = len(self.sources)
                self.sources.append(src)
                self.audio.append(data)
            self.tracks[i] = replace(t,source=changed[t.source])

    def duplicate(self, number, start=None):
        if not 1 <= number <= len(self.tracks):
            raise ValueError("Regione non valida")
        t = self.tracks[number-1]
        if t.empty and self.sources[t.source].audio:
            raise ValueError("Registra prima di duplicare una regione vuota")
        duplicate = replace(t, start=t.start+t.length if start is None else start)
        self.tracks.insert(number, duplicate)
        try:
            self.validate()
        except Exception:
            self.tracks.pop(number)
            raise

    def remove(self, number):
        if not 1 <= number <= len(self.tracks):
            raise ValueError("Regione non valida")
        if len(self.tracks) <= 1:
            raise ValueError("La sessione deve contenere almeno una regione")
        del self.tracks[number-1]

    def validate(self):
        if not self.tracks:
            raise ValueError("La sessione deve contenere almeno una traccia")
        for t in self.tracks:
            dsp.checked(t.fx)
            if not all(type(v) is int and v >= 0 for v in (t.source, t.start, t.length, t.trim, t.fade_in, t.fade_out, t.lane)):
                raise ValueError("Posizioni non valide")
            if t.source >= len(self.sources) or not t.length or t.trim+t.length > self.sources[t.source].frames:
                raise ValueError("Taglio esterno alla regione originale")
            if not (-60 <= t.gain <= 12 and -1 <= t.pan <= 1 and t.start+t.length <= RATE*7200):
                raise ValueError("Livello, posizione stereo o durata fuori intervallo")
            if type(t.solo) is not bool or type(t.mute) is not bool or not isinstance(t.name, str):
                raise ValueError("Controlli di traccia non validi")
            if not -60 <= t.clip_gain <= 12 or type(t.clip_mute) is not bool:
                raise ValueError("Controlli della regione non validi")
            if max(t.fade_in, t.fade_out) > t.length:
                raise ValueError("La dissolvenza supera la durata della regione")

    def edit(self, number, **changes):
        """Numero di riga a partire da 1. start, trim e length sono in frame."""
        if not 1 <= number <= len(self.tracks) or {"source","lane","empty"}.intersection(changes):
            raise ValueError("Traccia non valida")
        previous = self.tracks[number-1]
        old = self.tracks[:]
        if "fx" in changes:
            changes["fx"] = dsp.checked(changes["fx"])
        shared = {k:v for k,v in changes.items() if k in ("gain","pan","mute","solo","name","fx")}
        for i, t in enumerate(old):
            if t.lane == previous.lane:
                self.tracks[i] = replace(t, **(changes if i == number-1 else shared))
        try:
            self.validate()
        except Exception:
            self.tracks[:] = old
            raise

    def split(self, number, frame):
        if not 1 <= number <= len(self.tracks) or not isinstance(frame, int):
            raise ValueError("Traccia o posizione non valida")
        t = self.tracks[number-1]
        left = frame-t.start
        if not 0 < left < t.length:
            raise ValueError("Posiziona il cursore dentro la regione")
        if left < t.fade_in or t.length-left < t.fade_out:
            raise ValueError("Riduci la dissolvenza prima del taglio")
        self.tracks[number-1:number] = [replace(t, length=left, fade_out=0),
            replace(t, start=frame, trim=t.trim+left, length=t.length-left, fade_in=0)]

    def notes(self, number):
        if not 1 <= number <= len(self.tracks):
            raise ValueError("Regione non valida")
        clip = self.tracks[number-1]
        source = self.sources[clip.source]
        if source.audio:
            raise ValueError("Seleziona una regione MIDI")
        return list(clipped_notes(source, clip, self.bpm))

    def change_notes(self, number, changes, additions=()):
        """Modifica le note della regione e accetta nuove note immesse dall'utente."""
        notes = self.notes(number)
        t = self.tracks[number-1]
        source = self.sources[t.source]
        ticks = midi_length(t, self.bpm)
        for index, fields in changes.items():
            index = int(index)
            if not 1 <= index <= len(notes):
                raise ValueError("Indice della nota non valido")
            if fields is None:
                notes[index-1] = None
                continue
            keys = ("tick","length","pitch","velocity")
            if set(fields)-set(keys):
                raise ValueError("Campo MIDI sconosciuto")
            note = tuple(fields.get(k,v) for k,v in zip(keys,notes[index-1]))
            tick, duration, pitch, velocity = note
            if not all(type(v) is int for v in note) or not (
                0 <= tick < ticks and 0 < duration <= ticks-tick and
                0 <= pitch <= 127 and 1 <= velocity <= 127
            ):
                raise ValueError(f"Valori fuori intervallo alla nota {index}")
            notes[index-1] = note
        for row in additions:
            tick,length,pitch,velocity = row
            if not all(type(v) is int for v in row) or not (0<=tick<ticks and
                    0<length<=ticks-tick and 0<=pitch<=127 and 1<=velocity<=127):
                raise ValueError("Nuova nota fuori dai limiti della regione MIDI")
            notes.append(tuple(row))
        edited = replace(source, modified=True, frames=t.length, ticks=ticks,
                         notes=tuple(sorted(n for n in notes if n)))
        data = decode(edited,self.bpm,self.warnings)
        self.tracks[number-1] = replace(t, source=len(self.sources), trim=0,empty=False)
        self.sources.append(edited)
        self.audio.append(data)

    def describe(self):
        rows = []
        for number, t in enumerate(self.tracks, 1):
            s = self.sources[t.source]
            rows.append(dict(asdict(t), number=number, original_track=s.number,track=self.lane_number(t),
                             kind=self.track_type(t),program=s.program if not s.audio else None,
                             file=s.audio.name if s.audio else None, offset=s.offset+t.trim,
                             start_seconds=t.start/RATE, midi_events=0 if s.audio else len(self.notes(number))))
        return dict(band=self.folder.name if self.folder else None, bpm=self.bpm, sample_rate=RATE,
                    frames=self.duration, tracks=rows, warnings=sorted(self.warnings))

    def save(self, path, template=None):
        from bandwriter import write_band
        self.validate()
        self.path = write_band(self, path, template)

    def first_region(self, track):
        groups = self.lanes()
        if not 1<=track<=len(groups):
            raise ValueError("Traccia non valida")
        lane = groups[track-1][0].lane
        return next(i for i,t in enumerate(self.tracks,1) if t.lane==lane)

    def set_fx(self, track, values, reset=False):
        index = self.first_region(track)
        old = self.tracks[index-1].fx
        self.edit(index,fx=values if reset else old | values)

    def analyze(self, track=None):
        return dsp.measure(self,track)

    def normalize(self, track, target=-1, unit="peak"):
        idx = self.first_region(track)
        if unit not in ("peak","lufs") or not -60<=target<=0:
            raise ValueError("Usa peak o lufs, con obiettivo fra -60 e 0")
        stats = self.analyze(track)
        measured = stats["peak_dbfs" if unit=="peak" else "integrated_lufs"]
        if measured is None:
            raise ValueError("Traccia silenziosa o troppo breve")
        delta = target-measured
        if unit=="lufs" and stats["true_peak_dbtp"] is not None:
            delta = min(delta,-1-stats["true_peak_dbtp"])
        gain = self.tracks[idx-1].gain+delta
        self.edit(idx,gain=round(max(-60,min(12,gain)),3))
        return self.tracks[idx-1].gain

    def separation_input(self, number):
        if not 1<=number<=len(self.tracks):
            raise ValueError("Regione non valida")
        t = self.tracks[number-1]
        if not self.sources[t.source].audio:
            raise ValueError("Seleziona una regione audio")
        return self.audio[t.source][t.trim:t.trim+t.length]

    def attach_parts(self, number, parts):
        t = self.tracks[number-1]
        lane = max(c.lane for c in self.tracks)
        for name,data in parts.items():
            lane += 1
            src = Source(lane,name,0,0,len(data),audio=Path(name+".wav"),imported=True)
            self.tracks.append(replace(t,source=len(self.sources),lane=lane,name=name,trim=0,
                                       clip_mute=False,mute=False,solo=t.solo,fx={}))
            self.sources.append(src)
            self.audio.append(data)
        self.edit(number,clip_mute=True)

    def separate(self, number):
        from separate import separate
        parts,device = separate(self.separation_input(number))
        self.attach_parts(number,parts)
        return device

    def mix(self, start, count, isolate=None):
        """Rendering ripetibile, indipendente dal cursore del lettore."""
        signature = tuple((t.source,t.lane,t.start,t.trim,t.length,t.clip_gain,t.clip_mute,
                           t.gain,t.pan,t.solo,t.mute,t.fade_in,t.fade_out,tuple(t.fx.items()))
                          for t in self.tracks)
        if (signature!=self._signature or self._offline.cursor!=start
                or isolate!=self._offline.isolate):
            self._offline = Mixer()
            self._signature = signature
            if start and any(t.fx for t in self.tracks):
                for pos in range(0,start,65536):
                    self._offline.render(self,pos,min(65536,start-pos),isolate)
        return self._offline.render(self,start,count,isolate)

    def export(self, path, isolate=None, rate=RATE, bits=32, bitrate=192):
        self.validate()
        if isolate is not None and not 1 <= isolate <= len(self.lanes()):
            raise ValueError("Indice di traccia non valido")
        suffix = Path(path).suffix.lower()
        path = safe_output(path, suffix)
        fmt = suffix[1:]
        if fmt in ("mid","midi"):
            atomic(path, lambda temp: midi_output(self, temp, isolate))
            return
        def render(temp):
            with tempfile.TemporaryDirectory() as work:
                wav = Path(work)/"mix.wav"
                with sf.SoundFile(wav, "w", RATE, 2, format="WAV", subtype="FLOAT") as f:
                    for pos in range(0, self.duration, 65536):
                        f.write(self.mix(pos, min(65536, self.duration-pos), isolate))
                convert(wav, temp, fmt, rate, bits, bitrate)
        atomic(path, render)

    def video(self, source, output):
        from media import ffmpeg, video_input
        dest = Path(output).resolve()
        if dest.suffix.lower() not in (".mp4",".mov",".mkv") or dest.exists():
            raise ValueError("Scegli un nuovo file MP4, MOV o MKV")
        safe_output(dest,dest.suffix.lower())
        dest.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=dest.parent) as work:
            mix = Path(work)/"audio.wav"
            result = Path(work)/("video"+dest.suffix)
            self.export(mix,rate=48000,bits=32)
            ffmpeg("-copyts","-start_at_zero",*video_input(source),"-i",mix,
                   "-map","0:v:0","-map","1:a:0","-map_chapters","-1",
                   "-c:v","copy","-c:a","aac","-b:a","256k","-af","apad","-shortest",result)
            result.rename(dest)

    def stems(self, path, fmt="wav", **settings):
        root = Path(path)
        root.parent.mkdir(parents=True, exist_ok=True)
        if root.exists() or any(p.suffix.lower()==".band" for p in root.parents):
            raise ValueError("Scegli una nuova cartella esterna al progetto")
        with tempfile.TemporaryDirectory(dir=root.parent) as temp:
            folder = Path(temp)/"tracks"
            folder.mkdir()
            for i, group in enumerate(self.lanes(), 1):
                name = "".join(c if c.isalnum() or c in " -_" else "_" for c in group[0].name)[:65]
                if fmt == "mid" and self.sources[group[0].source].audio:
                    continue
                self.export(folder/f"{i:02} {name}.{fmt}", isolate=i, **settings)
            if not any(folder.iterdir()):
                raise ValueError("Nessuna traccia esportabile")
            folder.rename(root)


def main():
    parser = argparse.ArgumentParser(description="Litti Garage Studio")
    parser.add_argument("--fx",nargs=2,action="append",default=[],metavar=("TRACCIA","JSON"))
    parser.add_argument("--reset-fx",type=int)
    parser.add_argument("--analyze",action="store_true",help="Misura il mix o la traccia indicata con --track")
    parser.add_argument("--normalize",nargs=3,metavar=("TRACCIA","peak/lufs","OBIETTIVO"))
    parser.add_argument("--separate",type=int,metavar="REGIONE")
    parser.add_argument("--video",nargs=2,metavar=("ORIGINALE","NUOVO_VIDEO"))
    parser.add_argument("--notes", type=int, help="Elenca le note della regione MIDI")
    parser.add_argument("--edit-notes", nargs=2, metavar=("REGIONE","JSON"))
    parser.add_argument("project", nargs="?")
    parser.add_argument("--add", action="append", default=[])
    parser.add_argument("--new-track",nargs=2,action="append",default=[],metavar=("TIPO","NOME"))
    parser.add_argument("--remove-track",type=int,metavar="TRACCIA")
    parser.add_argument("--track-type",nargs=2,metavar=("TRACCIA","TIPO"))
    parser.add_argument("--inputs",action="store_true",help="Elenca periferiche audio e porte MIDI")
    parser.add_argument("--record",nargs=4,metavar=("TIPO","PERIFERICA","SECONDI","CARTELLA"))
    parser.add_argument("--input-channel",type=int,help="Canale da 1, prima porta per una coppia stereo")
    parser.add_argument("--at",type=float,default=0,help="Posizione di registrazione in secondi")
    parser.add_argument("--listen",action="store_true",help="Ascolta il mix durante la registrazione")
    parser.add_argument("--edit", action="append", default=[], help="JSON con number (regione da 1) e proprietà")
    parser.add_argument("--split", action="append", default=[], nargs=2, type=int, metavar=("REGIONE","FRAME"))
    parser.add_argument("--duplicate", type=int)
    parser.add_argument("--remove", type=int)
    parser.add_argument("--template")
    parser.add_argument("--save", help="Nuova cartella .band")
    parser.add_argument("--export", "--wav", dest="output")
    parser.add_argument("--track", type=int, help="Traccia da isolare, da 1")
    parser.add_argument("--stems")
    parser.add_argument("--format", choices=["wav","mp3","flac","aiff","mid"],default="wav")
    parser.add_argument("--bits",type=int,default=24)
    parser.add_argument("--bitrate",type=int,default=192)
    parser.add_argument("--rate",type=int,default=RATE)
    args = parser.parse_args()
    try:
        if args.inputs:
            from recording import inputs
            print(json.dumps(dict(audio=inputs(),midi=inputs(True)),indent=2))
            return
        project = Session(args.project)
        if args.add:
            project.add(args.add)
        for kind,name in args.new_track:
            project.new_track(kind,name)
        if args.track_type:
            number,kind = args.track_type
            project.change_type(int(number),kind)
        if args.remove_track is not None:
            project.remove_track(args.remove_track)
        for number, frame in args.split:
            project.split(number, frame)
        if args.duplicate:
            project.duplicate(args.duplicate)
        if args.remove:
            project.remove(args.remove)
        for change in args.edit:
            project.edit(**json.loads(change))
        if args.edit_notes:
            project.change_notes(int(args.edit_notes[0]),json.loads(args.edit_notes[1]))
        if args.separate is not None:
            project.separate(args.separate)
        if args.reset_fx is not None:
            project.set_fx(args.reset_fx,{},reset=True)
        for lane, settings in args.fx:
            project.set_fx(int(lane),json.loads(settings))
        if args.normalize:
            lane,unit,target = args.normalize
            project.normalize(int(lane),float(target),unit)
        if args.record:
            from recording import record_for
            kind,device,seconds,folder = args.record
            take = record_for(project,kind,int(device),float(seconds),folder,args.input_channel,
                              args.track,args.at,args.listen)
        project.validate()
        if args.save:
            project.save(args.save, args.template)
        quality = dict(rate=args.rate,bits=args.bits,bitrate=args.bitrate)
        if args.output:
            project.export(args.output,args.track,**quality)
        if args.stems:
            project.stems(args.stems,args.format,**quality)
        if args.video:
            project.video(*args.video)
        report = project.describe()
        if args.record:
            report["recording"] = take
        if args.analyze:
            report["analysis"] = project.analyze(args.track)
        if args.notes:
            report["notes"] = project.notes(args.notes)
        print(json.dumps(report, indent=2))
    except Exception as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
