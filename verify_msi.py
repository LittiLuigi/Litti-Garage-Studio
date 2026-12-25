"""Controlli in sola lettura sul pacchetto Windows x64, con Python 3.12."""
import argparse
import hashlib
from pathlib import Path
import msilib as m
from build_msi import NAME, PROGRAM, VERSION, guid


def rows(db, table, *fields):
    names = ",".join("`"+key+"`" for key in fields)
    view = db.OpenView(f"SELECT {names} FROM `{table}`")
    view.Execute(None)
    result = []
    while record := view.Fetch():
        result.append(tuple(record.GetString(i+1) for i in range(len(fields))))
    view.Close()
    return result


def verify(package):
    db = m.OpenDatabase(str(package),m.MSIDBOPEN_READONLY)
    try:
        props = dict(rows(db,"Property","Property","Value"))
        assert props["ProductVersion"]==VERSION and props["ProductCode"]==guid(VERSION)
        assert props["UpgradeCode"]==guid("upgrade")
        assert "DESKTOPICON" not in props
        secure = props["SecureCustomProperties"].split(";")
        assert {"INSTALLDIR","DESKTOPICON","LGS_PREVIOUS"}<=set(secure)
        controls = rows(db,"Control","Dialog_","Control","Type","Property")
        for form in ("Welcome","Folder"):
            assert (form,"Path","PathEdit","INSTALLDIR") in controls
        assert ("Welcome","Desktop","CheckBox","DESKTOPICON") in controls
        assert ("Folder","Folders","DirectoryList","INSTALLDIR") in controls
        assert ("Folder","Drives","DirectoryCombo","INSTALLDIR") in controls
        events = rows(db,"ControlEvent","Dialog_","Control_","Event","Argument")
        assert ("Welcome","Browse","SpawnDialog","Folder") in events
        for form,button in [("Welcome","Go"),("Folder","OK")]:
            assert (form,button,"SetTargetPath","INSTALLDIR") in events
        assert ("Folder","Cancel","Reset","0") in events
        components = dict(rows(db,"Component","Component","Condition"))
        assert components["DesktopLink"]=='DESKTOPICON = "1"'
        assert not components["C1"]
        links = rows(db,"Shortcut","Directory_","Component_","Target","WkDir")
        assert ("DesktopFolder","DesktopLink","[#F1]","INSTALLDIR") in links
        assert ("ProgramMenuFolder","C1","[#F1]","INSTALLDIR") in links
        assert dict(rows(db,"File","File","FileName"))["F1"].split("|")[-1]==PROGRAM
        for table in ("InstallUISequence","InstallExecuteSequence"):
            actions = dict(rows(db,table,"Action","Condition"))
            assert {"AppSearch","RestoreInstallDir","RestoreDesktopIcon","FindRelatedProducts"}<=actions.keys()
        print(NAME,VERSION,"controlli, preferenze, componenti e collegamenti OK")
    finally:
        db.Close()


def manifest(root):
    files = {}
    for path in root.rglob("*"):
        if path.is_file():
            with path.open("rb") as source:
                files[path.relative_to(root)] = hashlib.file_digest(source,"sha256").digest()
    return files


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("package",type=Path)
    parser.add_argument("--compare",nargs=2,type=Path,metavar=("BUNDLE","EXTRACTED"))
    args = parser.parse_args()
    verify(args.package)
    if args.compare:
        first,second = map(manifest,args.compare)
        assert Path(PROGRAM) in first and first==second
        print(len(first),"file identici")
