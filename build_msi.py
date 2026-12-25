"""Crea l'installer per utente usando Windows Installer e CPython 3.12 x64."""
import argparse
from pathlib import Path
import tempfile
from uuid import UUID, uuid5
import msilib as m
from msilib import schema, sequence

NAME = "Litti Garage Studio"
VERSION = "1.5.0"
NS = UUID("5ccabc78-2001-4601-8c83-b5c9d74e4f07")
PROGRAM = NAME+".exe"
SETTINGS = r"Software\Litti\GarageStudio\Installer"


def guid(key):
    return "{"+str(uuid5(NS,key)).upper()+"}"


def destination_dialogs(db):
    d = m.Dialog(db,"Welcome",50,50,412,233,3,NAME,"Path","Go","Cancel")
    d.text("Heading",16,12,380,24,3,"{&Title}"+NAME+"  "+VERSION)
    d.text("Summary",16,40,380,29,3,
           "Installa per il tuo account Windows. Sono inclusi editor, terminale e server MCP. "
           "Il programma sarà disponibile nel menu Start.")
    d.line("Top",16,74,380,1)
    d.text("Label",16,84,380,14,3,"{&Section}Cartella di installazione")
    d.control("Path","PathEdit",16,102,297,20,3,"INSTALLDIR",None,"Browse","Cartella di installazione|")
    d.pushbutton("Browse",320,101,76,21,3,"&Sfoglia...","Desktop").event("SpawnDialog","Folder")
    d.text("Hint",16,128,380,23,3,"Scegli una cartella dedicata in cui puoi scrivere. Tieni i progetti separati.")
    d.checkbox("Desktop",16,154,380,20,3,"DESKTOPICON","Crea un collegamento sul &desktop","Go")
    d.line("Line",0,188,412,1)
    go = d.pushbutton("Go",238,199,76,22,3,"&Installa","Cancel")
    go.event("SetTargetPath","INSTALLDIR","1",1)
    go.event("EndDialog","Return","1",2)
    d.pushbutton("Cancel",320,199,76,22,3,"Annulla","Path").event("EndDialog","Exit")

    d = m.Dialog(db,"Folder",50,50,412,295,3,"Cartella di installazione","Folders","OK","Cancel")
    d.text("Heading",16,12,380,24,3,"{&Title}Scegli la cartella")
    d.control("Drives","DirectoryCombo",16,43,207,90,3|0x70000,"INSTALLDIR",None,"Up",
              "Unità e cartelle|").mapping("IgnoreChange","IgnoreChange")
    d.pushbutton("Up",230,42,66,21,3,"&Risali","New").event("DirectoryListUp","0")
    d.pushbutton("New",302,42,94,21,3,"&Nuova cartella","Folders").event("DirectoryListNew","0")
    d.control("Folders","DirectoryList",16,70,380,122,7,"INSTALLDIR",None,"Path","Cartelle|")
    d.text("Label",16,201,380,14,3,"Percorso completo")
    d.control("Path","PathEdit",16,218,380,20,3,"INSTALLDIR",None,"OK","Percorso completo|")
    d.line("Line",0,250,412,1)
    ok = d.pushbutton("OK",218,261,96,22,3,"&Usa cartella","Cancel")
    ok.event("SetTargetPath","INSTALLDIR","1",1)
    ok.event("EndDialog","Return","1",2)
    cancel = d.pushbutton("Cancel",320,261,76,22,3,"Annulla","Drives")
    cancel.event("Reset","0","1",1)
    cancel.event("EndDialog","Return","1",2)


def dialogs(db):
    m.add_data(db,"TextStyle",[("Normal","Segoe UI",9,None,0),("Title","Segoe UI",14,2768166,1)])
    m.add_data(db,"InstallUISequence",[
        ("CostInitialize",None,800),("FileCost",None,900),("CostFinalize",None,1000),
        ("Welcome","NOT Installed",1100),("Maintain","Installed AND NOT REMOVE",1101),
        ("Progress",None,1200),("ExecuteAction",None,1300),
        ("Done",None,-1),("Stopped",None,-2),("Failed",None,-3)])
    m.add_data(db,"TextStyle",[("Section","Segoe UI",9,None,1)])
    destination_dialogs(db)
    d = m.Dialog(db,"Maintain",50,50,360,182,3,NAME,"Cancel","Cancel","Cancel")
    d.text("Heading",16,12,328,26,3,"{&Title}"+NAME)
    d.text("Summary",16,46,325,55,3,
           "Questa versione è già installata. Per cambiare cartella o collegamenti, "
           "chiudi il programma, scegli Rimuovi e riapri il pacchetto.")
    d.text("Place",16,103,325,31,3,"[INSTALLDIR]")
    d.line("Line",0,139,360,1)
    go = d.pushbutton("Go",186,150,76,21,3,"Rimuovi","Cancel")
    go.event("Remove","ALL","1",1)
    go.event("EndDialog","Return","1",2)
    d.pushbutton("Cancel",270,150,74,21,3,"Annulla","Go").event("EndDialog","Exit")
    d = m.Dialog(db,"Progress",50,50,360,112,1,NAME,"Title",None,None)
    d.text("Title",16,15,320,26,3,"{&Title}Operazione in corso")
    d.control("Bar","ProgressBar",16,56,328,12,1,None,None,None,None).mapping("SetProgress","Progress")
    for key,title in [("Done","Operazione completata"),("Stopped","Operazione annullata"),
                      ("Failed","Operazione non riuscita")]:
        d = m.Dialog(db,key,50,50,360,106,3,NAME,"OK","OK","OK")
        d.text("Heading",16,15,330,32,3,"{&Title}"+title)
        d.pushbutton("OK",266,65,76,21,3,"Chiudi","OK").event("EndDialog","Return")


def install_options(db):
    m.add_data(db,"Property",[("SecureCustomProperties","LGS_PREVIOUS;INSTALLDIR;DESKTOPICON")])
    m.add_data(db,"CheckBox",[("DESKTOPICON","1")])
    m.add_data(db,"Directory",[("DesktopFolder","TARGETDIR",".")])
    # Il collegamento opzionale ha un componente autonomo con chiave per utente.
    m.add_data(db,"Component",[("DesktopLink",guid("desktop-link"),"DesktopFolder",
                                260,'DESKTOPICON = "1"',"DesktopKey")])
    m.add_data(db,"FeatureComponents",[("Editor","DesktopLink")])
    m.add_data(db,"Shortcut",[("DesktopApp","DesktopFolder","LGS|"+NAME,"DesktopLink",
                              "[#F1]",None,NAME,None,"App.ico",0,1,"INSTALLDIR")])
    m.add_data(db,"Registry",[
        ("DesktopKey",1,SETTINGS,"DesktopIcon","1","DesktopLink"),
        ("FolderKey",1,SETTINGS,"InstallDir","[INSTALLDIR]","C1")])
    # AppSearch legge le preferenze prima della rimozione dell'MSI precedente.
    # FirstSequence evita di riattivare la casella deselezionata nella finestra.
    for i,(name,prop) in enumerate([("InstallDir","INSTALLDIR"),("DesktopIcon","DESKTOPICON")]):
        previous = "OLD_"+prop
        action = "Restore"+name
        m.add_data(db,"RegLocator",[(name,1,SETTINGS,name,18)])
        m.add_data(db,"AppSearch",[(previous,name)])
        m.add_data(db,"CustomAction",[(action,51|256,prop,"["+previous+"]")])
        for table in ("InstallUISequence","InstallExecuteSequence"):
            m.add_data(db,table,[(action,previous+" AND NOT "+prop,410+i)])


def build(root, destination):
    if not m.Win64:
        raise ValueError("Usa Python 3.12 per Windows x64")
    if destination.exists() or destination.suffix.lower()!=".msi":
        raise ValueError("Scegli un nome .msi libero")
    files = [root/name for name in (PROGRAM,"litti-garage-cli.exe","litti-garage-mcp.exe")]
    files += sorted(p for p in (root/"_internal").rglob("*") if p.is_file())
    if len(files)<4 or any(not f.is_file() or not f.resolve().is_relative_to(root)
            or f.suffix.lower() in {".litti",".mp3",".wav",".aif",".aiff",".mid",".flac",".midi"}
            or any(p.suffix.lower()==".band" for p in f.parents) for f in files):
        raise ValueError("Contenuto della distribuzione non valido")
    db = m.init_database(str(destination),schema,NAME,guid(VERSION),VERSION,"Litti")
    info = db.GetSummaryInformation(3)
    info.SetProperty(m.PID_WORDCOUNT,10)
    info.SetProperty(m.PID_PAGECOUNT,400)
    info.Persist()
    m.add_data(db,"Property",[("DefaultUIFont","Normal"),("ARPPRODUCTICON","App.ico"),
                              ("ARPNOMODIFY","1"),("UpgradeCode",guid("upgrade"))])
    m.add_data(db,"Icon",[("App.ico",m.Binary(str(Path(__file__).with_name("studio.ico"))))])
    m.add_data(db,"InstallUISequence",[("FindRelatedProducts",None,200),("AppSearch",None,400)])
    m.add_data(db,"Upgrade",[(guid("upgrade"),None,VERSION,None,0,None,"LGS_PREVIOUS")])
    m.add_data(db,"InstallExecuteSequence",[
        (name,condition,1510 if name=="RemoveExistingProducts" else order)
        for name,condition,order in sequence.InstallExecuteSequence])
    m.add_data(db,"AdminExecuteSequence",sequence.AdminExecuteSequence)
    m.add_data(db,"AdminUISequence",[row for row in sequence.AdminUISequence if row[2]>0])
    dialogs(db)
    m.add_data(db,"Directory",[("TARGETDIR",None,"SourceDir"),
        ("ProgramMenuFolder","TARGETDIR","."),("LocalAppDataFolder","TARGETDIR","."),
        ("Programs","LocalAppDataFolder","Programs"),("INSTALLDIR","Programs","LGS|"+NAME)])
    m.add_data(db,"Feature",[("Editor",None,NAME,"Editor, CLI e MCP",1,1,"INSTALLDIR",0)])
    folders = {root:"INSTALLDIR"}
    def directory(path):
        if path not in folders:
            parent = directory(path.parent)
            key = "D"+str(len(folders))
            m.add_data(db,"Directory",[(key,parent,key+"|"+path.name)])
            folders[path] = key
        return folders[path]

    cabinet = []
    for i,f in enumerate(files,1):
        key = "F"+str(i)
        c = "C"+str(i)
        rk = "R"+str(i)
        relative = f.relative_to(root).as_posix()
        m.add_data(db,"Component",[(c,guid(relative),directory(f.parent),260,None,rk)])
        m.add_data(db,"Registry",[(rk,1,r"Software\Litti\GarageStudio\Files",guid(relative),"1",c)])
        m.add_data(db,"FeatureComponents",[("Editor",c)])
        m.add_data(db,"File",[(key,c,key+"|"+f.name,f.stat().st_size,None,None,512,i)])
        cabinet.append((str(f),key))
    m.add_data(db,"Shortcut",[("StartApp","ProgramMenuFolder","LGS|"+NAME,"C1",
                              "[#F1]",None,NAME,None,"App.ico",0,1,"INSTALLDIR")])
    install_options(db)
    m.add_data(db,"Media",[(1,len(files),None,"#studio.cab",None,None)])
    with tempfile.TemporaryDirectory(dir=destination.parent) as work:
        cab = str(Path(work)/"studio.cab")
        m.FCICreate(cab,cabinet)
        m.add_stream(db,"studio.cab",cab)
        db.Commit()
        db.Close()
    print(destination, len(files),"file")


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("bundle",type=Path)
    parser.add_argument("output",type=Path)
    args = parser.parse_args()
    build(args.bundle.resolve(),args.output.resolve())
