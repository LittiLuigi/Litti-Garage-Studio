# pyinstaller --clean Studio.spec
from PyInstaller.utils.hooks import collect_dynamic_libs
from imageio_ffmpeg import get_ffmpeg_exe

common = dict(
    binaries=collect_dynamic_libs("_sounddevice_data", search_patterns=["libportaudio64bit*.dll"])
             + collect_dynamic_libs("_soundfile_data")
             + [(get_ffmpeg_exe(), "imageio_ffmpeg/binaries"), ("lgs_audio.dll",".")],
    hiddenimports=["_cffi_backend"],
    excludes=["scipy", "matplotlib", "pandas", "pytest", "tkinter", "IPython"],
)
gui = Analysis(["editor.py"], **common)
cli = Analysis(["studio.py"], **common)
bridge = Analysis(["studio_mcp.py"], **common)
window = EXE(PYZ(gui.pure), gui.scripts, [], exclude_binaries=True, name="Litti Garage Studio",
             icon="studio.ico", console=False, upx=False)
terminal = EXE(PYZ(cli.pure), cli.scripts, [], exclude_binaries=True, name="litti-garage-cli",
               icon="studio.ico", console=True, upx=False)
assistant = EXE(PYZ(bridge.pure), bridge.scripts, [], exclude_binaries=True, name="litti-garage-mcp",
                icon="studio.ico", console=True, upx=False)
bundle = COLLECT(window, terminal, assistant, gui.binaries, cli.binaries, bridge.binaries,
                 gui.datas, cli.datas, bridge.datas,
                 name="Litti Garage Studio", upx=False)
