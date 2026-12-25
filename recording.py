"""Registrazione locale. I callback acquisiscono dati solo dopo l'avvio esplicito."""
from collections import defaultdict, deque
from datetime import datetime
from pathlib import Path
from queue import Queue, Full
from threading import Thread
from time import perf_counter
from uuid import uuid4

import mido
import numpy as np
import rtmidi
import sounddevice as sd
import soundfile as sf

from garage import RATE, PPQ, Source
from mixer import Mixer
from studio import decode


def inputs(midi=False):
    if midi:
        ports = rtmidi.MidiIn().get_ports()
        return [dict(id=i,name=name,channels=16,api="MIDI") for i,name in enumerate(ports)]
    apis = sd.query_hostapis()
    devices = [dict(id=i,name=d["name"],channels=d["max_input_channels"],
                    rate=round(d["default_samplerate"]),api=apis[d["hostapi"]]["name"])
               for i,d in enumerate(sd.query_devices()) if d["max_input_channels"]]
    return sorted(devices,key=lambda d:(d["id"]!=sd.default.device[0],d["id"]))


def input_format(device, first, channels):
    if first<0 or channels not in (1,2) or first+channels>device["channels"]:
        raise ValueError("Canali di ingresso non disponibili")
    for rate in dict.fromkeys((RATE,device["rate"])):
        for count in dict.fromkeys((first+channels,device["channels"])):
            try:
                sd.check_input_settings(device=device["id"],channels=count,samplerate=rate,dtype="float32")
                return rate,count
            except sd.PortAudioError:
                pass
    raise ValueError("Formato non disponibile. Prova un altro driver o ingresso.")


def midi_notes(events, end, channel, bpm):
    pending = defaultdict(deque)
    held = defaultdict(list)
    pedal = set()
    notes = []

    def finish(note,when):
        start,pitch,velocity = note
        notes.append((start,max(1,when-start),pitch,velocity))

    for elapsed,msg in events:
        if len(msg)<3 or not 0<=elapsed<=end:
            continue
        ch = msg[0]&15
        if channel is not None and ch!=channel:
            continue
        tick = round(elapsed*bpm*PPQ/60)
        kind,key,value = msg[0]&240,msg[1],msg[2]
        if kind==176 and key==64:
            if value>=64:
                pedal.add(ch)
            else:
                pedal.discard(ch)
                for note in held.pop(ch,[]):
                    finish(note,tick)
        elif kind==144 and value:
            pending[ch,key].append((tick,key,value))
        elif kind in (128,144) and pending[ch,key]:
            note = pending[ch,key].popleft()
            if ch in pedal:
                held[ch].append(note)
            else:
                finish(note,tick)
    ticks = max(1,round(end*bpm*PPQ/60))
    for group in (*pending.values(),*held.values()):
        for note in group:
            finish(note,ticks)
    if not notes:
        raise ValueError("Nessuna nota ricevuta. Controlla porta e canale MIDI.")
    return tuple(sorted(notes)),max(ticks,max(n[0]+n[1] for n in notes))


class Capture:
    def __init__(self, project, frame, kind, device, channel, folder, backing=True, program=0):
        self.project,self.frame,self.kind = project,frame,kind
        self.device,self.channel,self.program = device,channel,program
        self.backing = backing and bool(project.tracks) and frame<project.duration
        self.midi = kind in ("midi","drums")
        self.channels = 2 if kind=="stereo" else 1
        self.rate = RATE
        self.inputs = self.output = self.worker = self.port = None
        self.blocks = Queue(maxsize=256)
        self.events = []
        self.ready = self.origin = None
        self.frames = self.xruns = self.peak = 0
        self.error = None
        self.cursor = frame
        self.mixer = Mixer()
        self.limit = min(3600,7200-frame/RATE)
        stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        self.path = Path(folder).resolve()/("REC_"+stamp+"_"+uuid4().hex[:8]+(".mid" if self.midi else ".wav"))

    def play(self,out,count,timing,status):
        if self.origin is None:
            delay = timing.outputBufferDacTime-timing.currentTime
            self.origin = perf_counter()+(delay if 0<=delay<=2 else 0)
        try:
            if status.output_underflow:
                self.xruns += 1
            if self.cursor<self.project.duration:
                block = self.mixer.render(self.project,self.cursor,count)
                np.clip(block,-1,1,out=out)
            else:
                out.fill(0)
            self.cursor += count
        except Exception as exc:
            self.error = str(exc)
            out.fill(0)

    def receive(self,data,count,timing,status):
        if self.origin is None or self.error:
            return
        if status.input_overflow:
            self.xruns += 1
        if self.frames==0:
            # Scarta il preroll del microfono fino al primo campione udibile del mix.
            lag = timing.currentTime-timing.inputBufferAdcTime
            first = perf_counter()-(lag if 0<=lag<=2 else count/self.rate)
            skip = max(0,round((self.origin-first)*self.rate))
            if skip>=count:
                return
            data = data[skip:]
        data = data[:max(0,round(self.limit*self.rate)-self.frames),self.channel:self.channel+self.channels]
        if not len(data):
            return
        self.peak = max(self.peak,float(np.max(abs(data))))
        try:
            self.blocks.put_nowait(data.copy())
            self.frames += len(data)
        except Full:
            self.error = "Il disco non ha tenuto il passo. Registrazione interrotta."

    def note(self,event,_=None):
        if self.origin is not None:
            elapsed = perf_counter()-self.origin
            msg = event[0]
            if 0<=elapsed<=self.limit and len(msg)>=3 and (
                    self.channel is None or self.channel==msg[0]&15):
                self.events.append((elapsed,tuple(msg)))
                if msg[0]&240==144:
                    self.peak = max(self.peak,msg[2]/127)

    def write(self,stream):
        try:
            with stream:
                while True:
                    data = self.blocks.get()
                    if data is None:
                        break
                    stream.write(data)
        except Exception as exc:
            self.error = str(exc)

    def start(self):
        if self.limit<=0 or any(p.suffix.lower()==".band" for p in self.path.parents):
            raise ValueError("Usa una posizione entro due ore e una cartella esterna al progetto")
        self.path.parent.mkdir(parents=True,exist_ok=True)
        if self.device not in inputs(self.midi):
            raise ValueError("Periferica non disponibile. Riapri il pannello di registrazione.")
        try:
            if self.backing:
                self.output = sd.OutputStream(samplerate=RATE,channels=2,dtype="float32",
                                              blocksize=512,latency="low",callback=self.play)
            if self.midi:
                self.port = rtmidi.MidiIn()
                self.port.open_port(self.device["id"])
                self.port.set_callback(self.note)
            else:
                self.rate,count = input_format(self.device,self.channel,self.channels)
                self.inputs = sd.InputStream(device=self.device["id"],samplerate=self.rate,channels=count,
                                             dtype="float32",blocksize=512,latency="low",callback=self.receive)
                file = sf.SoundFile(self.path,"x",self.rate,self.channels,subtype="FLOAT",format="WAV")
                self.worker = Thread(target=self.write,args=(file,),daemon=True)
                self.worker.start()
                self.inputs.start()
            self.ready = perf_counter()
            if self.output:
                self.output.start()
            else:
                self.origin = perf_counter()
        except Exception:
            self.close()
            raise

    def elapsed(self):
        return max(0,perf_counter()-self.origin) if self.origin is not None else 0

    def check(self):
        if self.error:
            return self.error
        if (self.inputs and not self.inputs.active) or (self.output and not self.output.active):
            return "Flusso audio interrotto. Verifica la periferica."
        if self.port and not self.port.is_port_open():
            return "Porta MIDI non disponibile."
        if self.ready and perf_counter()-self.ready>4 and (self.origin is None or (not self.midi and not self.frames)):
            return "La periferica non sta inviando dati audio."

    def close(self):
        for stream in (self.inputs,self.output,self.port):
            if stream is not None:
                try:
                    if stream is self.port:
                        stream.close_port()
                    else:
                        stream.close()
                except Exception as exc:
                    self.error = str(exc)
        self.inputs = self.output = self.port = None
        if self.worker:
            while self.worker.is_alive():
                try:
                    self.blocks.put(None,timeout=.1)
                    break
                except Full:
                    pass
            self.worker.join()
            self.worker = None

    def finish(self,name,track=None):
        end = min(self.limit,self.elapsed())
        self.close()
        if self.error:
            raise RuntimeError(self.error)
        if not self.midi:
            if not self.frames:
                raise ValueError("Nessun campione ricevuto.")
            return self.project.attach_audio(self.path,self.frame,track,name)
        notes,ticks = midi_notes(self.events,end,self.channel,self.project.bpm)
        channel = 9 if self.kind=="drums" else (self.channel if self.channel not in (None,9) else 0)
        frames = max(1,round(ticks*60*RATE/(self.project.bpm*PPQ)))
        src = Source(0,name,0,0,frames,notes=notes,ticks=ticks,program=self.program,channel=channel,imported=True)
        midi = mido.MidiFile(type=0,ticks_per_beat=PPQ)
        lane = midi.add_track()
        lane.append(mido.MetaMessage("set_tempo",tempo=mido.bpm2tempo(self.project.bpm)))
        lane.append(mido.Message("program_change",channel=channel,program=self.program))
        events = []
        for tick,length,pitch,velocity in notes:
            events.extend([(tick,velocity,pitch),(tick+length,0,pitch)])
        previous = 0
        for tick,velocity,pitch in sorted(events):
            lane.append(mido.Message("note_on" if velocity else "note_off",channel=channel,
                                     note=pitch,velocity=velocity,time=tick-previous))
            previous = tick
        lane.append(mido.MetaMessage("end_of_track",time=ticks-previous))
        with self.path.open("xb") as file:
            midi.save(file=file)
        data = decode(src,self.project.bpm,self.project.warnings)
        return self.project.insert_take(src,data,self.frame,track)


def record_for(project,kind,device,seconds,folder,channel=None,track=None,at=0,listen=False):
    """Comando locale esplicito, durata in secondi, canali da 1."""
    from time import sleep
    midi = kind in ("midi","drums")
    if kind not in ("mono","stereo","midi","drums") or not 0<=at<7200 or not 0<seconds<=min(3600,7200-at):
        raise ValueError("Tipo, inizio o durata di registrazione non validi")
    selected = next((d for d in inputs(midi) if d["id"]==device),None)
    if not selected or (channel is not None and not 1<=channel<=selected["channels"]):
        raise ValueError("Controlla periferica e canale con --inputs")
    index = None if channel is None and midi else (channel or 1)-1
    program = 0
    if track is not None:
        clip = project.tracks[project.first_region(track)-1]
        if project.track_type(clip)!=kind:
            raise ValueError("Tipo di ingresso diverso dalla traccia")
        program = project.sources[clip.source].program
    cap = Capture(project,round(at*RATE),kind,selected,index,folder,listen,program)
    cap.limit = seconds
    cap.start()
    try:
        while cap.elapsed()<seconds:
            error = cap.check()
            if error:
                raise RuntimeError(error)
            sleep(.01)
        cap.finish(cap.path.stem,track)
    finally:
        cap.close()
    return {"file":str(cap.path),"interruptions":cap.xruns}
