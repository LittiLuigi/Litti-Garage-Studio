"""Lettura non distruttiva di progetti GarageBand per Mac con Alternatives/000."""
from dataclasses import dataclass
from pathlib import Path
import plistlib
import struct
import hashlib

PPQ = 960
RATE = 44100


@dataclass
class Source:
    number: int
    name: str
    start: int
    offset: int
    frames: int
    audio: Path | None = None
    notes: tuple = ()
    ticks: int = 0
    key: int = -1
    index: int = 0
    event: bytes = b""
    channel: int = 9
    program: int = 0
    imported: bool = False
    modified: bool = False


def integer(data, offset, size=4):
    if offset + size > len(data):
        raise ValueError("Record GarageBand incompleto")
    return int.from_bytes(data[offset:offset+size], "little")


def records(data):
    if data[:4] != b"#G\xc0\xab" or integer(data, 16) != len(data)-24:
        raise ValueError("Formato ProjectData non riconosciuto o incompleto")
    pos = 24
    while pos < len(data):
        size = integer(data, pos+28)
        end = pos+36+size
        if end > len(data):
            raise ValueError("Blocco di progetto incompleto")
        group, key, index = struct.unpack_from("<III", data, pos+6)
        yield data[pos:pos+4][::-1], group, key, index, data[pos+36:end]
        pos = end


def placements(payload):
    # Il tempo è espresso in tick con 16 bit di parte frazionaria.
    pos = 0
    while pos < len(payload)-16:
        event = payload[pos:pos+80]
        if len(event) != 80 or event[0] not in (0x20, 0x24) or event[23] != 0x89:
            raise ValueError("Evento di montaggio non supportato")
        tick = integer(event, 2, 6)/65536 - 34560
        pos += 80
        # Un evento vincolato al filmato può avere una coda supplementare.
        if payload[pos:pos+8] == b"\x00"*7 + b"\xbe":
            event += payload[pos:pos+16]
            pos += 16
        yield event[20], tick, event
    if pos != len(payload)-16 or payload[pos] != 0xf1:
        raise ValueError("Fine sequenza di montaggio non riconosciuta")


def read_notes(data):
    pos = 0
    while pos < len(data)-16:
        status = data[pos]
        if status & 0xf0 in (0xb0, 0xc0, 0xd0, 0xe0, 0xa0):
            pos += 16
            continue
        if status & 0xf0 != 0x90 or pos+32 > len(data)-16:
            raise ValueError("Tipo di evento MIDI non riconosciuto")
        tick = integer(data, pos+4)-38400
        length = integer(data, pos+28)
        pitch, velocity = data[pos+12], data[pos+11]
        if not (0 <= tick and 0 < length and pitch < 128 and velocity < 128):
            raise ValueError("Evento MIDI non valido")
        yield tick, length, pitch, velocity
        pos += 32
    if pos != len(data)-16 or data[pos] != 0xf1:
        raise ValueError("Sequenza MIDI incompleta")


def read_band(folder):
    folder = Path(folder).resolve()
    alt = folder/"Alternatives"/"000"
    if not (alt/"ProjectData").is_file():
        raise ValueError("Serve un progetto .band con Alternatives/000. Il formato storico XML non è ancora supportato.")
    meta = plistlib.loads((alt/"MetaData.plist").read_bytes())
    raw = (alt/"ProjectData").read_bytes()
    bpm = float(meta["BeatsPerMinute"])
    if (meta["SampleRate"], meta["SongSignatureNumerator"], meta["SongSignatureDenominator"]) != (RATE, 4, 4):
        raise ValueError("Questa versione legge progetti in 4/4 a 44,1 kHz")
    files, regions, sequences, events = {}, {}, {}, {}
    for tag, group, key, index, payload in records(raw):
        if tag == b"AuFl":
            size = integer(payload, 8, 2)*2
            files[key] = payload[10:10+size].decode("utf-16le")
        elif tag == b"AuRg":
            regions[key, index] = (integer(payload, 6), integer(payload, 22))
        elif tag == b"MSeq" and group == 23:
            size = integer(payload, 16, 2)
            name = payload[18:18+size].decode("utf-8", "replace")
            sequences[key] = (name, integer(payload, len(payload)-214))
        elif tag == b"EvSq" and group == 23:
            events[key] = payload
        elif tag == b"EvSq" and group == 3:
            if len(payload) != 48 or integer(payload, 16) != round(bpm*10000):
                raise ValueError("Mappa del tempo variabile o incoerente")

    def frame(tick):
        return round(tick*60*RATE/(bpm*PPQ))

    sources = []
    for track, tick, event in placements(events[4]):
        if tick < 0:
            raise ValueError("Inizio prima della prima battuta non gestito")
        start = frame(tick)
        if event[0] == 0x24:
            key = integer(event, 44)
            offset, length = regions[key, integer(event, 40)]
            path = (folder/"Media"/"Audio Files"/files[key]).resolve()
            if not path.is_relative_to(folder) or not path.is_file():
                raise ValueError("File audio mancante o esterno: "+files[key])
            sources.append(Source(track, path.stem, start, offset, length, audio=path, key=key, index=integer(event, 40), event=event))
        else:
            key = integer(event, 32)
            name, ticks = sequences[key]
            notes = tuple(read_notes(events[key]))
            channel = events[key][0] & 15 if notes else 9
            sources.append(Source(track, name, start, 0, frame(tick+ticks)-start,
                                  notes=notes, ticks=ticks, key=key, event=event, channel=channel))
    if not sources:
        raise ValueError("Nessuna regione audio o MIDI riconosciuta")
    sources.sort(key=lambda s: (s.number, s.start))
    return sources, bpm, hashlib.sha256(raw).hexdigest()
