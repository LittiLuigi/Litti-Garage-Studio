"""Menu di progetto, cronologia e integrazioni locali."""
import json
import os
from pathlib import Path
import sys
from PySide6.QtCore import QUrl
from PySide6.QtGui import QCursor, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (QApplication, QDialog, QFileDialog, QHBoxLayout, QLabel,
                               QMenu, QMenuBar, QPlainTextEdit, QPushButton, QVBoxLayout)

MENU_STYLE = """
QMenuBar { background:#202936; padding:2px 6px; border-bottom:1px solid #354050; }
QMenuBar::item { padding:5px 11px; background:transparent; }
QMenu { background:#222d3a; padding:4px; border:1px solid #485669; }
QMenu::item { padding:6px 26px 6px 18px; }
QMenu::item:disabled {color:#8090a4;}
QMenu::separator {height:1px; background:#3c4958; margin:4px 8px;}
QMenuBar::item:selected, QMenu::item:selected { background:#346260; color:white; }
"""


def powershell_token(value):
    return "'" + str(value).replace("'", "''") + "'"


def claude_command():
    # Il launcher npm può sopravvivere alla disinstallazione della relativa CLI.
    base = Path(os.environ.get("APPDATA", Path.home()/"AppData/Roaming"))/"Claude"/"claude-code"
    if base.is_dir():
        versions = [p for p in base.glob("*/*/claude.exe") if p.is_file()
                    and all(part.isdecimal() for part in p.parent.parent.name.split("."))]
        if versions:
            latest = max(versions,key=lambda p:tuple(map(int,p.parent.parent.name.split("."))))
            return "& "+powershell_token(latest)
    return "claude"


def local_config(folder):
    frozen = getattr(sys, "frozen", False)
    program = Path(sys.executable)
    if frozen:
        program = program.with_name("litti-garage-mcp.exe")
    args = [] if frozen else [str(Path(__file__).with_name("studio_mcp.py"))]
    args.append(str(folder))
    config = {"mcpServers":{"litti-garage":{"command":str(program),"args":args}}}
    tokens = " ".join(map(powershell_token,[program,*args]))
    return json.dumps(config, ensure_ascii=False, indent=2), claude_command()+" mcp add --scope local litti-garage -- "+tokens


def connect_ai(editor):
    folder = QFileDialog.getExistingDirectory(editor, "Scegli una cartella dedicata alle sessioni per le AI")
    if not folder:
        return
    root = Path(folder).resolve()
    if root == root.parent or any(p.suffix.lower()==".band" for p in (root,*root.parents)):
        editor.error("Scegli la cartella che contiene i progetti, evitando la radice del disco.")
        return
    config, command = local_config(root)
    dialog = QDialog(editor)
    dialog.setWindowTitle("Collega Claude e altre AI • MCP locale")
    dialog.resize(670,425)
    layout = QVBoxLayout(dialog)
    label = QLabel("Il client potrà leggere i progetti salvati in questa cartella e creare nuove copie ed esportazioni. "
                   "Usa solo progetti di fiducia. Il client può condividere i dati letti con il proprio servizio. "
                   "Le modifiche aperte vanno salvate prima di usare l’AI.")
    label.setWordWrap(True)
    layout.addWidget(label)
    box = QPlainTextEdit(config)
    box.setReadOnly(True)
    layout.addWidget(box)
    note = QLabel("Unisci il blocco al file MCP del client. Con Claude Code puoi invece eseguire il comando in PowerShell dalla cartella di lavoro.")
    note.setWordWrap(True)
    layout.addWidget(note)
    controls = QHBoxLayout()
    layout.addLayout(controls)
    def copy(value):
        QApplication.clipboard().setText(value)
        box.setPlainText(value)
        note.setText("Copiato negli appunti. La configurazione del client resta sotto il tuo controllo.")
    for name,value in [("Copia JSON MCP",config),("Copia comando Claude Code",command)]:
        btn = QPushButton(name)
        btn.clicked.connect(lambda _, data=value: copy(data))
        controls.addWidget(btn)
    done = QPushButton("Chiudi")
    done.clicked.connect(dialog.accept)
    controls.addWidget(done)
    dialog.exec()


class Menus:
    def __init__(self, editor, body):
        self.editor = e = editor
        self.bar = QMenuBar(e)
        body.setMenuBar(self.bar)
        self.need_project = []
        def item(menu, label, callback, key=None, project=False):
            action = menu.addAction(label)
            if key:
                action.setShortcut(QKeySequence(key))
            action.triggered.connect(lambda checked=False: callback())
            if project:
                self.need_project.append(action)
            return action

        file = self.bar.addMenu("&File")
        item(file,"Nuovo",e.new,"Ctrl+N")
        item(file,"Apri progetto .band…",e.pick_band,"Ctrl+O")
        item(file,"Apri vecchia sessione .litti…",e.pick_session,"Ctrl+L")
        item(file,"Importa audio o MIDI…",e.import_files,"Ctrl+I")
        file.addSeparator()
        item(file,"Salva nuova versione .band…",e.save,"Ctrl+S",True)
        item(file,"Esporta…",e.export,"Ctrl+Shift+E",True)
        item(file,"Esporta video con il mix…",e.export_video,project=True)
        file.addSeparator()
        item(file,"Esci",e.close,"Alt+F4")

        edit = self.bar.addMenu("&Modifica")
        self.undo = item(edit,"Annulla",e.undo,"Ctrl+Z")
        self.redo = item(edit,"Ripristina",e.redo,"Ctrl+Y")
        self.redo.setShortcuts([QKeySequence("Ctrl+Y"),QKeySequence("Ctrl+Shift+Z")])
        self.history = edit.addMenu("Cronologia")
        self.history.aboutToShow.connect(self.history_items)
        edit.addSeparator()
        self.regions = [
            item(edit,"Dividi al cursore",e.split,"Ctrl+D",True),
            item(edit,"Duplica regione",e.duplicate,"Ctrl+R",True),
            item(edit,"Silenzia regione",e.mute_clip,project=True),
            item(edit,"Note MIDI…",e.note_editor,project=True),
            item(edit,"Elimina regione",e.remove,"Delete",True)]
        tracks = self.bar.addMenu("&Traccia")
        item(tracks,"Nuova traccia…",e.track_panel,"Ctrl+Shift+N")
        item(tracks,"Registra da periferica…",lambda:e.track_panel("record"),"R")
        self.track_type = item(tracks,"Tipo e strumento…",lambda:e.track_panel("type"),project=True)
        self.drop_track = item(tracks,"Elimina traccia intera…",e.drop_track,"Ctrl+Delete",True)
        audio = self.bar.addMenu("&Audio")
        self.effects = item(audio,"Equalizzatore ed effetti…",e.effects,"Ctrl+E",True)
        self.loop = item(audio,"Ripeti in loop",e.toggle_loop,"L",True)
        self.loop.setCheckable(True)
        item(audio,"Ripeti la regione selezionata",e.loop_region,project=True)
        self.clear_loop = item(audio,"Cancella intervallo di loop",e.clear_loop,"Shift+L")
        audio.addSeparator()
        self.separate = item(audio,"Separa la regione in quattro tracce",e.split_sources,project=True)
        audio.addSeparator()
        item(audio,"Analizza traccia…",e.analyze,project=True)
        item(audio,"Analizza mix…",lambda:e.analyze(True),project=True)
        item(audio,"Normalizza picco…",lambda:e.normalize("peak"),project=True)
        item(audio,"Normalizza volume in LUFS…",lambda:e.normalize("lufs"),project=True)
        tools = self.bar.addMenu("&Strumenti")
        self.scissors = item(tools,"Forbici",e.scissors.click,"Ctrl+T")
        self.scissors.setCheckable(True)
        e.scissors.toggled.connect(self.cut_mode)
        item(tools,"Puntatore",lambda:e.scissors.setChecked(False),"Esc")
        self.snap = item(tools,"Griglia 1/16",e.snap.click)
        self.snap.setCheckable(True)
        e.snap.toggled.connect(self.snap.setChecked)
        view = self.bar.addMenu("&Vista")
        item(view,"Ingrandisci",lambda:e.zoom(2),"Ctrl++",True)
        item(view,"Riduci",lambda:e.zoom(.5),"Ctrl+-",True)
        item(view,"Adatta alla finestra",e.fit,"Ctrl+0",True)
        item(view,"Torna all’inizio",e.rewind,"Home",True)
        windows = self.bar.addMenu("&Windows")
        self.folder = item(windows,"Apri cartella del progetto",lambda:self.open_url(
            QUrl.fromLocalFile(str(e.project.path.parent))))
        self.path = item(windows,"Copia percorso del progetto",lambda:QApplication.clipboard().setText(str(e.project.path)))
        windows.addSeparator()
        item(windows,"Impostazioni audio…",lambda:self.open_url(QUrl("ms-settings:sound")))
        ai = self.bar.addMenu("&AI")
        item(ai,"Collega Claude e altre AI…",lambda:connect_ai(e))
        e.view.context.connect(self.popup)

    def cut_mode(self, on):
        v = self.editor.view
        self.scissors.setChecked(on)
        v.cutting = on
        v.guide = None
        v.hover(v.mapFromGlobal(QCursor.pos()))
        v.update()

    def open_url(self, url):
        if not QDesktopServices.openUrl(url):
            self.editor.error("Windows non ha aperto la destinazione.")

    def popup(self):
        menu = QMenu(self.editor)
        menu.addActions(self.regions)
        menu.addActions([self.effects,self.separate])
        menu.addActions([self.track_type,self.drop_track])
        menu.addSeparator()
        menu.addActions([self.undo,self.redo])
        menu.exec(QCursor.pos())
        menu.deleteLater()

    def history_items(self):
        self.history.clear()
        e = self.editor
        for title,source,target in [("Annulla",e.undo_stack,e.redo_stack),("Ripristina",e.redo_stack,e.undo_stack)]:
            if source:
                self.history.addSection(title + " fino a questa azione inclusa")
                for i,state in enumerate(reversed(source),1):
                    action = self.history.addAction(f"{i}   {state[0]}")
                    action.triggered.connect(lambda _,s=source,t=target,n=i:e.restore(s,t,n))

    def refresh(self):
        e = self.editor
        for item,btn,stack,title in [(self.undo,e.undo_button,e.undo_stack,"Annulla"),
                                     (self.redo,e.redo_button,e.redo_stack,"Ripristina")]:
            item.setEnabled(bool(stack))
            btn.setEnabled(bool(stack))
            item.setText(title + ("  ·  "+stack[-1][0] if stack else ""))
            btn.setToolTip(item.text()+"   "+item.shortcut().toString())
        self.history.setEnabled(bool(e.undo_stack or e.redo_stack))
        for act in self.need_project:
            act.setEnabled(bool(e.project))
        self.regions[3].setEnabled(e.note_button.isEnabled())
        self.separate.setEnabled(bool(e.project and not e.note_button.isEnabled()))
        self.regions[4].setEnabled(bool(e.project and len(e.project.tracks)>1))
        if e.project:
            self.regions[2].setText("Riattiva regione" if e.project.tracks[e.view.index].clip_mute else "Silenzia regione")
        for act in (self.folder,self.path):
            act.setEnabled(bool(e.project and e.project.path))
