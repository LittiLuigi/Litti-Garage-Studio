"""Conversioni per l'importazione, il mix e le parti MIDI già registrate."""
from collections import defaultdict, deque
from pathlib import Path
import subprocess
import tempfile
import mido
import soundfile as sf
from imageio_ffmpeg import get_ffmpeg_exe
from garage import Source, PPQ, RATE

BITRATES = (96, 128, 160, 192, 256, 320)
RATES = (44100, 48000, 88200, 96000)
VIDEO = {".mp4":"mov",".mov":"mov",".m4v":"mov",".mkv":"matroska",".webm":"matroska",".avi":"avi"}
FORMATS = {"wav": ("pcm_s16le", "pcm_s24le", "pcm_f32le"),
           "aiff": ("pcm_s16be", "pcm_s24be", "pcm_f32be"),
           "flac": ("s16", "s32")}


def ffmpeg(*args):
    result = subprocess.run([get_ffmpeg_exe(), "-hide_banner", "-nostdin", "-v", "error", "-y",
                             *map(str, args)], capture_output=True,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode:
        raise ValueError(result.stderr.decode("utf-8", "replace")[-600:] or "Conversione audio fallita")


def video_input(path):
    kind = VIDEO.get(Path(path).suffix.lower())
    if not kind or not Path(path).is_file():
        raise ValueError("Seleziona un video locale MP4, MOV, M4V, MKV, WebM o AVI")
    return ["-protocol_whitelist","file","-f",kind,"-i",Path(path).resolve()]


def audio_input(path):
    if Path(path).suffix.lower() in VIDEO:
        with tempfile.TemporaryDirectory() as work:
            wav = Path(work)/"sound.wav"
            ffmpeg("-copyts","-start_at_zero",*video_input(path),"-map","0:a:0","-af",
                   "aresample=44100:first_pts=0","-ac",2,"-c:a","pcm_f32le",wav)
            return sf.read(wav,dtype="float32",always_2d=True)[0]
    channels = 2
    try:
        info = sf.info(path)
        if info.channels==1:
            channels = 1
        if info.samplerate == RATE and info.channels in (1, 2):
            return sf.read(path, dtype="float32", always_2d=True)[0]
    except sf.LibsndfileError:
        pass
    with tempfile.TemporaryDirectory() as work:
        wav = Path(work)/"audio.wav"
        ffmpeg("-i", path, "-map", "0:a:0", "-ac", channels, "-ar", RATE, "-c:a", "pcm_f32le", wav)
        return sf.read(wav, dtype="float32", always_2d=True)[0]


def convert(wav, output, fmt, rate, bits, bitrate):
    if rate not in RATES:
        raise ValueError("Frequenza non valida")
    if fmt == "mp3":
        if bitrate not in BITRATES or rate > 48000:
            raise ValueError("MP3 richiede 44,1 o 48 kHz e un bitrate supportato")
        args = ["-c:a", "libmp3lame", "-b:a", str(bitrate)+"k"]
    elif fmt in FORMATS and bits in (16, 24, 32) and not (fmt == "flac" and bits == 32):
        encoding = FORMATS[fmt][(16, 24, 32).index(bits)]
        args = ["-sample_fmt", encoding] if fmt == "flac" else ["-c:a", encoding]
    else:
        raise ValueError("Formato o profondità non supportati")
    ffmpeg("-i", wav, "-ar", rate, *args, "-f", fmt, output)


def midi_input(path, bpm):
    """Mantiene il tempo reale del file anche quando contiene variazioni di tempo."""
    midi = mido.MidiFile(path)
    if midi.type == 2 or midi.ticks_per_beat <= 0:
        raise ValueError("Usa MIDI formato 0 o 1 con divisione metrica")
    messages = []
    for track_id, track in enumerate(midi.tracks):
        tick = 0
        for msg in track:
            tick += msg.time
            messages.append((tick, track_id, msg))
    tempo = 500000
    previous = 0
    seconds = 0
    pending = defaultdict(deque)
    channels = defaultdict(int)
    notes = defaultdict(list)
    for tick, number, msg in sorted(messages, key=lambda a: a[0]):
        seconds += mido.tick2second(tick-previous, midi.ticks_per_beat, tempo)
        previous = tick
        now = round(seconds*bpm*PPQ/60)
        if msg.type == "set_tempo":
            tempo = msg.tempo
        elif msg.type == "program_change":
            channels[msg.channel] = msg.program
        elif msg.type in ("note_on", "note_off"):
            queue = pending[number, msg.channel, msg.note]
            if msg.type == "note_on" and msg.velocity:
                queue.append((now, msg.velocity, channels[msg.channel]))
            elif queue:
                start, velocity, program = queue.popleft()
                notes[number, msg.channel, program].append((start, max(1, now-start), msg.note, velocity))
    if not notes or any(pending.values()):
        raise ValueError("Il MIDI è vuoto o contiene note senza fine")
    for (number, channel, program), group in notes.items():
        ticks = max(pos+duration for pos, duration, _, _ in group)
        name = midi.tracks[number].name or path.stem
        yield Source(0, f"{name} · {channel+1}", 0, 0, max(1, round(ticks*60*RATE/(bpm*PPQ))),
                     notes=tuple(sorted(group)), ticks=ticks, channel=channel, program=program, imported=True)


def midi_length(clip, bpm):
    """Arrotonda i confini comuni una volta, anche dopo più tagli."""
    factor = bpm*PPQ/(60*RATE)
    return max(1, round((clip.trim+clip.length)*factor)-round(clip.trim*factor))


def clipped_notes(source, clip, bpm):
    factor = bpm*PPQ/(60*RATE)
    trim = round(clip.trim*factor)
    end = min(source.ticks, trim+midi_length(clip, bpm))
    for tick, length, pitch, velocity in source.notes:
        first = max(tick, trim)
        last = min(tick+length, end)
        if first < last:
            yield first-trim, last-first, pitch, velocity


def midi_output(project, path, lane=None):
    midi = mido.MidiFile(type=1, ticks_per_beat=PPQ)
    conductor = midi.add_track()
    conductor.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(project.bpm)))
    for i, group in enumerate(project.lanes(), 1):
        if lane is not None and i != lane:
            continue
        events = []
        for clip in group:
            s = project.sources[clip.source]
            if s.audio:
                continue
            start = round(clip.start*PPQ*project.bpm/(60*RATE))
            events.append((start, 1, mido.Message("program_change", channel=s.channel, program=s.program)))
            for tick, duration, pitch, velocity in clipped_notes(s, clip, project.bpm):
                events.append((start+tick, 2, mido.Message("note_on", channel=s.channel, note=pitch, velocity=velocity)))
                events.append((start+tick+duration, 0, mido.Message("note_off", channel=s.channel, note=pitch, velocity=0)))
        if events:
            track = midi.add_track(group[0].name.encode("latin1","replace").decode("latin1"))
            previous = 0
            for tick, _, msg in sorted(events, key=lambda e: e[:2]):
                track.append(msg.copy(time=tick-previous))
                previous = tick
    if len(midi.tracks) == 1:
        raise ValueError("Seleziona almeno una parte MIDI")
    midi.save(path)
