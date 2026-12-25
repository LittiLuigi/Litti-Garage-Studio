"""Interfaccia MCP stdio per una singola cartella di progetti locali."""
import argparse
from contextlib import redirect_stdout
import os
import sys
from pathlib import Path
import tempfile
from typing import Annotated, Literal

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import BaseModel, ConfigDict, Field
import soundfile as sf
from studio import Session, RATE
from media import VIDEO
from dsp import PARAMS, PRESETS, SPACES

READ = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)
CREATE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False)
Index = Annotated[int, Field(ge=1)]
Seconds = Annotated[float, Field(ge=0, le=7200, allow_inf_nan=False)]
Level = Annotated[float, Field(ge=-60, le=12, allow_inf_nan=False)]
INPUT = {".wav",".aif",".aiff",".mp3",".ogg",".flac",".mid",".midi"}
OUTPUT = {".wav",".aiff",".mp3",".flac",".mid"}


class Values(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Split(Values):
    op: Literal["split"]
    region: Index
    seconds: Seconds


class Edit(Values):
    op: Literal["edit"]
    region: Index
    start: Seconds | None = None
    trim: Seconds | None = None
    length: Seconds | None = None
    fade_in: Seconds | None = None
    fade_out: Seconds | None = None
    clip_gain: Level | None = None
    clip_mute: bool | None = None
    name: str | None = Field(default=None, min_length=1, max_length=128)
    gain: Level | None = None
    pan: float | None = Field(default=None, ge=-1, le=1)
    mute: bool | None = None
    solo: bool | None = None


class Note(Values):
    op: Literal["note"]
    region: Index
    index: Index
    tick: int | None = Field(default=None,ge=0)
    length: Index | None = None
    pitch: int | None = Field(default=None,ge=0,le=127)
    velocity: int | None = Field(default=None,ge=1,le=127)


class Arrange(Values):
    op: Literal["duplicate","remove"]
    region: Index


class Add(Values):
    op: Literal["import"]
    file: str
    seconds: Seconds = 0


class Effects(Values):
    op: Literal["fx"]
    track: Index
    settings: dict[str,float]
    reset: bool = False


class Normalize(Values):
    op: Literal["normalize"]
    track: Index
    unit: Literal["peak","lufs"]
    target: float = Field(ge=-60,le=0)


class Separate(Values):
    op: Literal["separate"]
    region: Index


Kind = Literal["mono","stereo","midi","drums"]


class NewTrack(Values):
    op: Literal["new_track"]
    kind: Kind
    name: str = Field(min_length=1,max_length=128)
    seconds: Seconds = 0
    bars: int = Field(default=4,ge=1,le=128)
    program: int = Field(default=0,ge=0,le=127)


class TrackType(Values):
    op: Literal["track_type"]
    track: Index
    kind: Kind
    program: int = Field(default=0,ge=0,le=127)


class RemoveTrack(Values):
    op: Literal["remove_track"]
    track: Index


class InsertAudio(Values):
    op: Literal["insert_audio"]
    track: Index
    file: str
    seconds: Seconds = 0


Action = (Split | Edit | Note | Arrange | Add | Effects | Normalize | Separate |
          NewTrack | TrackType | RemoveTrack | InsertAudio)


def check_folder(path: Path) -> Path:
    root = path.resolve(strict=True)
    if not root.is_dir() or root == root.parent or any(p.suffix.lower()==".band" for p in (root,*root.parents)):
        raise ValueError("Seleziona una cartella dedicata contenente le sessioni.")
    return root


def server(folder: Path) -> FastMCP:
    root = check_folder(folder)
    mcp = FastMCP("litti_garage_mcp", log_level="WARNING")

    def local(name: str, extensions: set[str], *, new=False) -> Path:
        if (not name or name[-1] in ". " or name.startswith(".") or Path(name).name != name
                or any(c in name for c in '/\\:*?"<>|') or Path(name).is_reserved()
                or Path(name).suffix.lower() not in extensions):
            raise ValueError("Usa solo un nome di file locale con estensione valida.")
        path = root/name
        if path.is_symlink() or path.is_junction() or path.resolve().parent != root:
            raise ValueError("Collegamento non ammesso.")
        if new:
            if path.exists():
                raise FileExistsError("Destinazione occupata. Usa un altro nome.")
        elif path.suffix.lower()==".band":
            if not path.is_dir():
                raise ValueError("Progetto assente.")
            for base, dirs, files in os.walk(path,followlinks=False):
                for entry in dirs+files:
                    candidate = Path(base)/entry
                    if candidate.is_symlink() or candidate.is_junction():
                        raise ValueError("Il progetto contiene collegamenti esterni.")
        elif not path.is_file():
            raise ValueError("File assente.")
        return path

    @mcp.tool(annotations=READ)
    def lgs_list(offset: int=0, limit: int=50) -> dict:
        """List available .band projects and importable file names. Use offset and limit (1–100)."""
        names = sorted(p.name for p in root.iterdir() if not p.is_symlink() and not p.is_junction()
                       and not p.name.startswith(".") and ((p.is_dir() and p.suffix.lower()==".band")
                       or (p.is_file() and p.suffix.lower() in INPUT | VIDEO.keys())))
        return page(names, offset, limit)

    def page(items, offset, limit):
        if not (0 <= offset and 1 <= limit <= 100):
            raise ValueError("Usa offset >= 0 e limite da 1 a 100.")
        return {"total":len(items),"offset":offset,"items":items[offset:offset+limit]}

    @mcp.tool(annotations=READ)
    def lgs_inspect(project: str, offset: int=0, limit: int=50) -> dict:
        """Read a saved project. number is a 1-based region, lane groups regions. Times are PCM frames except start_seconds."""
        s = Session(local(project,{".band"}))
        report = s.describe()
        report["regions"] = page(report.pop("tracks"),offset,limit)
        return dict(report, track_count=len(s.lanes()), seconds=s.duration/RATE)

    @mcp.tool(annotations=READ)
    def lgs_notes(project: str, region: Index, offset: int=0, limit: int=50) -> dict:
        """Read existing MIDI notes in the region. Rows are tick, length, pitch, velocity. First index is offset+1."""
        s = Session(local(project,{".band"}))
        return page(s.notes(region),offset,limit)

    def checked_media(file):
        path = local(file,INPUT | VIDEO.keys())
        if path.suffix.lower() not in (".mid",".midi",*VIDEO):
            info = sf.info(path)
            if info.duration>3600 or info.format not in ("WAV","WAVEX","AIFF","MP3","OGG","FLAC"):
                raise ValueError("Importa un file audio supportato di durata fino a un'ora.")
        return path

    def load(file):
        if file.lower().endswith(".band"):
            return Session(local(file,{".band"}))
        s = Session()
        s.add([checked_media(file)])
        return s

    @mcp.tool(annotations=READ)
    def lgs_effects() -> dict:
        """List track effects, valid ranges, defaults, steps, units and optional starting presets."""
        return {"parameters":{k:dict(zip(("label","min","max","default","step","unit"),v))
                              for k,v in PARAMS.items()},"presets":PRESETS,"spaces":SPACES}

    @mcp.tool(annotations=READ)
    def lgs_analyze(file: str, track: Index | None=None) -> dict:
        """Measure integrated LUFS, true and sample peaks, RMS and overloads of a .band, audio or video. Omit track for mix."""
        return load(file).analyze(track)

    @mcp.tool(annotations=CREATE)
    def lgs_separate(file: str, folder: str, region: Index=1) -> dict:
        """Separate ONE dry audio region from .band, audio or video into 4 aligned float WAVs in a new folder. Requires local Demucs."""
        from separate import separate
        if not folder or len(folder)>90 or not all(c.isalnum() or c in "-_ " for c in folder) or folder!=folder.strip():
            raise ValueError("Scegli un nome semplice per la nuova cartella")
        target = root/folder
        if target.exists() or target.is_symlink() or target.is_junction() or target.is_reserved():
            raise ValueError("Destinazione non disponibile")
        s = load(file)
        parts,device = separate(s.separation_input(region))
        with tempfile.TemporaryDirectory(dir=root) as work:
            dest = Path(work)/"parts"
            dest.mkdir()
            for name,data in parts.items():
                sf.write(dest/(name+".wav"),data,RATE,subtype="FLOAT")
            dest.rename(target)
        return {"folder":folder,"wav":[n+".wav" for n in parts],"device":device,
                "start_frame":s.tracks[region-1].start}

    @mcp.tool(annotations=CREATE)
    def lgs_edit(project: str, output: str, actions: list[Action], template: str | None=None) -> dict:
        """Save ordered edits as a NEW .band. Use 1-based current region numbers, renumber after each split, duplicate or removal.
        Split uses absolute seconds. All edit times in seconds, levels in dB. Note timing uses 960 ticks/quarter.
        Use fx with track and settings from lgs_effects, normalize with track, unit and target, or separate with region.
        new_track and track_type accept mono, stereo, midi or drums. remove_track removes the whole lane.
        insert_audio adds an existing recording to a numbered audio track. These operations never open a microphone.
        For standalone media or to add MIDI to audio-only projects specify an existing mixed .band template. Originals remain unchanged."""
        target = local(output,{".band"},new=True)
        if not 1<=len(actions)<=100:
            raise ValueError("Usa da 1 a 100 operazioni.")
        s = load(project)
        for a in actions:
            if isinstance(a,NewTrack):
                s.new_track(a.kind,a.name,round(a.seconds*RATE),a.bars,a.program)
            elif isinstance(a,TrackType):
                s.change_type(a.track,a.kind,a.program)
            elif isinstance(a,RemoveTrack):
                s.remove_track(a.track)
            elif isinstance(a,InsertAudio):
                source = checked_media(a.file)
                if source.suffix.lower() in (".mid",".midi"):
                    raise ValueError("Scegli una registrazione audio")
                s.attach_audio(source,round(a.seconds*RATE),a.track)
            elif isinstance(a, Split):
                s.split(a.region,round(a.seconds*RATE))
            elif isinstance(a, Edit):
                fields = a.model_dump(exclude_none=True,exclude={"region","op"})
                for key in ("start","trim","length","fade_in","fade_out"):
                    if key in fields:
                        fields[key] = round(fields[key]*RATE)
                s.edit(a.region,**fields)
            elif isinstance(a, Note):
                fields = a.model_dump(exclude_none=True,exclude={"region","op","index"})
                s.change_notes(a.region,{a.index:fields})
            elif isinstance(a, Add):
                s.add([checked_media(a.file)],round(a.seconds*RATE))
            elif isinstance(a, Effects):
                s.set_fx(a.track,a.settings,a.reset)
            elif isinstance(a, Normalize):
                s.normalize(a.track,a.target,a.unit)
            elif isinstance(a, Separate):
                s.separate(a.region)
            elif a.op=="duplicate":
                s.duplicate(a.region)
            else:
                s.remove(a.region)
        s.save(target,local(template,{".band"}) if template else None)
        return {"saved":target.name,"tracks":len(s.lanes()),"regions":len(s.tracks),
                "warnings":sorted(s.warnings),"mac_compatibility":"experimental"}

    @mcp.tool(annotations=CREATE)
    def lgs_export(project: str, output: str, track: Index | None=None, rate: int=44100,
                   bits: int=24, bitrate: int=192, effects: list[Effects] | None=None,
                   video: str | None=None) -> dict:
        """Render a saved .band or standalone media to a NEW .wav, .mp3, .aiff, .flac or .mid. Track is 1-based, omit for mix.
        Optional effects applied in memory. For .mp4/.mov/.mkv output set video to the source video filename to replace its audio with the mix.
        Use 16/24/32 bits or MP3 96/128/160/192/256/320 kbps. MID contains only instrument notes."""
        target = local(output,{".mp4",".mov",".mkv"} if video else OUTPUT,new=True)
        s = load(project)
        for fx in effects or []:
            s.set_fx(fx.track,fx.settings,fx.reset)
        if video:
            if track is not None:
                raise ValueError("Il video usa il mix completo")
            s.video(local(video,set(VIDEO)),target)
            return {"saved":target.name,"bytes":target.stat().st_size,"warnings":sorted(s.warnings)}
        with tempfile.TemporaryDirectory(dir=root) as work:
            temp = Path(work)/target.name
            s.export(temp,track,rate,bits,bitrate)
            temp.rename(target)
        return {"saved":target.name,"bytes":target.stat().st_size,"warnings":sorted(s.warnings)}

    return mcp


if __name__=="__main__":
    parser = argparse.ArgumentParser(description="Litti Garage Studio • MCP locale")
    parser.add_argument("folder", type=Path)
    app = server(parser.parse_args().folder)
    # Il wrapper UTF-8 del trasporto può chiudere il buffer a fine sessione.
    # PyInstaller deve poter svuotare ancora lo stdout originale.
    with os.fdopen(os.dup(sys.stdout.fileno()),"w",encoding="utf-8") as pipe:
        with redirect_stdout(pipe):
            app.run(transport="stdio")
