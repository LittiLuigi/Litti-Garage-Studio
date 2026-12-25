"""Scrittura sperimentale di una nuova versione del pacchetto Mac, con verifica nativa."""
from dataclasses import dataclass, replace
from pathlib import Path
import tempfile
import uuid
import json
import shutil
import plistlib
import soundfile as sf

from garage import integer, records, read_band, PPQ, RATE, placements
from media import clipped_notes, midi_length

END = bytes.fromhex("f1000000ffffff3f0000000000000000")


def put(data, offset, value, size=4):
    if offset < 0:
        offset += len(data)
    if not 0 <= offset <= len(data)-size:
        raise ValueError("Record di lunghezza inattesa")
    data[offset:offset+size] = int(value).to_bytes(size,"little")


@dataclass
class Block:
    header: bytearray
    data: bytearray

    @property
    def tag(self):
        return self.header[:4][::-1].decode("latin1")

    @property
    def key(self):
        return integer(self.header,10)

    @property
    def index(self):
        return integer(self.header,14)

    def clone(self, key, index=None):
        out = Block(self.header.copy(), self.data.copy())
        put(out.header,10,key)
        if index is not None:
            put(out.header,14,index)
        return out

    def pack(self):
        put(self.header,28,len(self.data))
        return self.header+self.data


def blocks(raw):
    pos = 24
    for *_, payload in records(raw):
        yield Block(bytearray(raw[pos:pos+36]), bytearray(payload))
        pos += 36+len(payload)


def midi_events(src, clip, bpm):
    data = bytearray()
    for tick, duration, pitch, velocity in clipped_notes(src, clip, bpm):
        msg = bytearray(32)
        msg[0] = 0x90 | src.channel
        put(msg,4,38400+tick)
        msg[11:13] = bytes((velocity,pitch))
        msg[15:17] = b"\x01\x80"
        msg[23] = 0x89
        put(msg,28,duration)
        data.extend(msg)
    return data+END


def new_file(model, key, name, path, audio):
    block = model.clone(key)
    data = block.data
    encoded = name.encode("utf-16le")
    old_length = integer(data,8,2)*2
    data[10:10+old_length] = encoded
    put(data,8,len(encoded)//2,2)
    put(data,2,key+4,2)
    offset = 20+len(encoded)
    data[offset:offset+128] = name.encode("ascii").ljust(128,b"\0")
    data[offset+128:offset+384] = b"Audio Files".ljust(256,b"\0")
    sf.write(path,audio,RATE,subtype="PCM_24",format="WAV" if path.suffix==".wav" else "AIFF")
    with path.open("rb") as f:
        header = f.read(8192)
    is_wav = path.suffix==".wav"
    first = header.index(b"data" if is_wav else b"SSND")+(8 if is_wav else 16)
    if data[-122:-118] != (b"EVAW" if is_wav else b"FFIA"):
        raise ValueError("Variante di file audio non supportata per la scrittura")
    put(data,-172,path.stat().st_size)
    put(data,-178,audio.shape[1],1)
    put(data,-114,first)
    put(data,-110,len(audio))
    put(data,-102,RATE)
    put(data,-98,audio.shape[1],2)
    put(data,-96,24,2)
    data[-94:-78] = uuid.uuid4().bytes
    put(data,-66,key//4+1)
    return block


def rename_region(region, name):
    text = name.encode("ascii","replace")[:60]
    data = region.data
    data[43:74] = text[:31].ljust(31,b"\0")
    previous = integer(data,74,2)
    data[76:76+previous+previous%2] = text+bytes(len(text)%2)
    put(data,74,len(text),2)


def arrange(session, target, using_template):
    alt = target/"Alternatives"/"000"
    binary = alt/"ProjectData"
    raw = binary.read_bytes()
    chunks = list(blocks(raw))
    meta = plistlib.loads((alt/"MetaData.plist").read_bytes())
    arrangement = [b for b in chunks if integer(b.header,6)==23]
    sequences = {b.key:b for b in arrangement if b.tag=="MSeq"}
    events = {b.key:b for b in arrangement if b.tag=="EvSq"}
    lane_table = [b for b in arrangement if b.tag=="Trak" and b.key==4 and b.data]
    files = {b.key:b for b in chunks if b.tag=="AuFl"}
    regions = {(b.key,b.index):b for b in chunks if b.tag=="AuRg"}
    old = list(placements(events[4].data))
    midi_model = next((e for _,_,e in old if e[0]==32), None)
    audio_model = next((e for _,_,e in old if e[0]==36), None)
    lanes = session.lanes()
    if len(lanes)>250 or not lane_table:
        raise ValueError("Tabella delle tracce non supportata")
    if not audio_model and any(session.sources[t.source].audio for t in session.tracks):
        raise ValueError("Usa un modello con una traccia audio")
    if not midi_model and any(not session.sources[t.source].audio for t in session.tracks):
        raise ValueError("Per aggiungere parti MIDI scegli un modello .band che contenga già una parte MIDI e una audio")
    if using_template:
        if float(meta["BeatsPerMinute"]) != session.bpm:
            for b in chunks:
                if b.tag=="EvSq" and integer(b.header,6)==3 and b.data:
                    put(b.data,16,round(session.bpm*10000))
            meta["BeatsPerMinute"] = session.bpm
        meta["VideoFiles"] = []
    audio_dir = target/"Media"/"Audio Files"
    audio_dir.mkdir(exist_ok=True,parents=True)
    file_keys = {}
    new_audio = []
    new_midi = []
    new_lanes = []
    schedule = []
    active = set()
    used_midi = set()
    counts = {}
    next_key = 0 if using_template else max(files, default=-4)+4
    next_sequence = max(sequences)+4
    next_id = max(e.index for e in events.values() if e.index < 0x7fffffff)+1
    original_files = [str(x) for x in meta["AudioFiles"]]
    templates = {k:e for _,_,e in old for k in [e[0]]}
    by_lane = {n:e for n,_,e in old}
    factor = session.bpm*PPQ/(60*RATE)
    # Le nuove righe utilizzano i canali del modello dello stesso tipo.
    available = {kind:[event for _,_,event in sorted(old, key=lambda a:a[0]) if event[0]==kind]
                 for kind in templates}
    for lane, group in enumerate(lanes,1):
        first = session.sources[group[0].source]
        kind = 36 if first.audio else 32
        prototype = by_lane.get(first.number)
        if using_template or not prototype or prototype[0]!=kind:
            prototype = available[kind][(lane-1)%len(available[kind])]
        strip = integer(prototype,16)
        lane_block = lane_table[prototype[20]-1].clone(4)
        put(lane_block.header,18,lane-1)
        if any(other.data[24:40]==lane_block.data[24:40] for other in new_lanes):
            lane_block.data[24:40] = uuid.uuid4().bytes
        new_lanes.append(lane_block)
        for t in group:
            s = session.sources[t.source]
            native = not using_template and not s.imported
            event = bytearray(s.event if native else prototype)
            event[20] = lane
            put(event,16,strip)
            if not native or t.start != s.start:
                put(event,2,round((34560+t.start*factor)*65536),6)
            if s.audio:
                if native:
                    key = s.key
                    name = s.audio.name
                    model = regions[key,s.index]
                    index = s.index
                else:
                    if t.source not in file_keys:
                        name = "LGS_"+uuid.uuid4().hex[:12]
                        file_model = files[integer(audio_model,44)]
                        name += ".wav" if file_model.data[-122:-118]==b"EVAW" else ".aif"
                        block = new_file(file_model,next_key,name,audio_dir/name,session.audio[t.source])
                        file_keys[t.source]=(next_key,name)
                        new_audio.append(block)
                        next_key+=4
                    key,name = file_keys[t.source]
                    model = regions[integer(audio_model,44),integer(audio_model,40)]
                    index = 0
                active.add("Audio Files/"+name)
                if (key,index) in counts:
                    index = max([i for k,i in list(regions)+list(counts) if k==key])+1
                counts[key,index] = True
                region = model.clone(key,index)
                if not native:
                    rename_region(region,Path(name).stem)
                if not native or t.trim or t.length!=s.frames:
                    put(region.data,6,(s.offset if native else 0)+t.trim,8)
                    put(region.data,14,0,8)
                    put(region.data,22,t.length,8)
                region.data[0] = 1
                if native and (key,index) in regions:
                    regions[key,index].data = region.data
                elif native:
                    after = max(i for i,b in enumerate(chunks) if b.tag=="AuRg" and b.key==key)
                    chunks.insert(after+1,region)
                else:
                    new_audio.append(region)
                put(event,40,index)
                put(event,44,key)
            else:
                model_key = s.key if native else integer(midi_model,32)
                if native and s.key not in used_midi:
                    key = s.key
                    seq, ev = sequences[key],events[key]
                else:
                    key = next_sequence
                    next_sequence += 4
                    seq = sequences[model_key].clone(key)
                    ev = events[model_key].clone(key,next_id)
                    put(seq.data,8,next_id)
                    next_id += 1
                    new_midi.append(seq)
                    new_midi.extend(b.clone(key) for b in arrangement if b.tag=="Trak" and b.key==model_key)
                    new_midi.append(ev)
                used_midi.add(key)
                if not native:
                    name = s.name.encode("ascii","replace")[:30]
                    size = integer(seq.data,16,2)
                    seq.data[18:18+size+size%2] = name+bytes(len(name)%2)
                    put(seq.data,16,len(name),2)
                    seq.data[-253:-222] = name.ljust(31,b"\0")
                put(event,32,key)
                put(seq.data,-70,strip)
                put(seq.data,-62,65536-lane,2)
                put(seq.data,-50,round(t.start*factor))
                put(seq.data,-214,midi_length(t, session.bpm))
                if not native or t.trim or t.length!=s.frames or s.modified or key!=s.key:
                    ev.data = midi_events(s,t,session.bpm)
            schedule.append((t.start,lane,event,t))
    schedule.sort(key=lambda item:item[:2])
    events[4].data = bytearray().join(e for _,_,e,_ in schedule)+END
    # Mantiene le tabelle di automazione preesistenti. Solo la lista di arrangiamento è sostituita.
    master = lane_table[-1].clone(4)
    put(master.header,18,len(new_lanes))
    result = []
    for b in chunks:
        if b is lane_table[0]:
            result.extend(new_lanes+[master])
        if b in lane_table:
            continue
        if using_template and b.tag in ("AuFl","AuRg"):
            if b is next(iter(files.values())):
                result.extend(new_audio)
            continue
        if using_template and b.tag in ("MSeq","EvSq","Trak") and integer(b.header,6)==23 and b.key in {integer(e,32) for _,_,e in old if e[0]==32}:
            continue
        if not using_template and b.tag=="AuRg" and (b.key,b.index) not in counts:
            b.data[0]=0
        result.append(b)
        if b is events[4]:
            result.extend(new_midi)
    if not using_template and new_audio:
        pos = max(i for i,b in enumerate(result) if b.tag=="AuRg")+1
        result[pos:pos] = new_audio
    updated = bytearray(raw[:24])+bytearray().join(b.pack() for b in result)
    put(updated,16,len(updated)-24)
    binary.write_bytes(updated)
    meta["NumberOfTracks"] = len(lanes)
    meta["AudioFiles"] = sorted(active)
    meta["UnusedAudioFiles"] = [] if using_template else sorted((set(meta.get("UnusedAudioFiles",[]))|set(original_files))-active)
    (alt/"MetaData.plist").write_bytes(plistlib.dumps(meta,fmt=plistlib.FMT_BINARY,sort_keys=False))

    # Prima del salvataggio definitivo verifica la struttura senza leggere le preferenze Windows.
    actual,bpm,digest = read_band(target)
    expected = sorted(schedule,key=lambda item:(item[1],item[0]))
    if bpm!=session.bpm or len(actual)!=len(expected):
        raise ValueError("Controllo di compatibilità fallito: numero di regioni o tempo")
    states = []
    for src,(start,lane,_,clip) in zip(actual,expected,strict=True):
        original = session.sources[clip.source]
        tolerance = 1 if original.audio else round(1/factor)+1
        if src.number!=lane or abs(src.start-start)>1 or abs(src.frames-clip.length)>tolerance:
            raise ValueError("Posizione o durata incoerente dopo il salvataggio")
        if original.audio:
            offset = 0 if using_template or original.imported else original.offset
            if not src.audio or src.offset!=offset+clip.trim:
                raise ValueError("Taglio del file audio incoerente")
        else:
            if list(clipped_notes(original,clip,session.bpm)) != list(clipped_notes(src,replace(clip,trim=0,length=src.frames),bpm)):
                raise ValueError("Eventi MIDI incoerenti dopo il salvataggio")
        state = {k:getattr(clip,k) for k in ("name","gain","pan","mute","solo","fade_in","fade_out","clip_gain","clip_mute")}
        for field in ("fade_in", "fade_out"):
            state[field] = min(state[field], src.frames)
        state["program"] = original.program
        state["channel"] = original.channel
        state["empty"] = clip.empty
        state["fx"] = clip.fx
        states.append(state)
    (target/"Resources").mkdir(exist_ok=True)
    (target/"Resources"/"LGS.json").write_text(json.dumps(dict(digest=digest,regions=states)),encoding="utf-8")


def write_band(session, path, template=None):
    target = Path(path).resolve()
    if target.suffix.lower()!=".band" or any(p.suffix.lower()==".band" for p in target.parents):
        raise ValueError("Scegli una nuova cartella con estensione .band esterna al progetto")
    if target.exists():
        raise FileExistsError("Nome già utilizzato. Scegli un nuovo nome per conservare la versione precedente.")
    if not template and session.folder is None:
        raise ValueError("Serve un progetto Mac di riferimento per creare il pacchetto .band")
    base = Path(template or session.folder).resolve()
    if not (base/"Alternatives/000/ProjectData").is_file() or target.is_relative_to(base):
        raise ValueError("Modello .band non valido")
    if not template and read_band(base)[2]!=session.digest:
        raise ValueError("Il progetto sorgente è cambiato. Riaprilo prima di salvare.")
    target.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=target.parent,prefix=".lgs-") as work:
        staging = Path(work)/target.name
        skips = ["._*",".DS_Store","LGS.json"]
        if template:
            skips.extend(["Media","WindowImage.jpg","Undo Data","Project File Backups"])
        shutil.copytree(base,staging,ignore=shutil.ignore_patterns(*skips))
        arrange(session,staging,bool(template))
        staging.rename(target)
    return target
