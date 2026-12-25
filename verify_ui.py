"""Regressione delle azioni Qt senza riproduzione, con progetti di prova locali."""
import os
import sys
import tempfile
from pathlib import Path

os.environ["QT_QPA_PLATFORM"]="offscreen"
from PySide6.QtWidgets import QApplication, QWidget
from PySide6.QtCore import QSettings, QPoint, Qt
from PySide6.QtTest import QTest
from editor import Editor, STYLE
from audio_panel import AudioPanel
from timeline import LEFT, HEADER


def check(w,path):
    errors = []
    w.error = errors.append
    w.open(path)
    w.activateWindow()
    w.view.setFocus()
    QApplication.processEvents()
    assert w.project and not errors
    assert not w.dirty and not w.undo_button.isEnabled()
    panel = AudioPanel(w)
    panel.fields["bass"].setValue(4)
    panel.fields["mid"].setValue(-2)
    panel.fields["treble"].setValue(1)
    assert panel.preview().shape==panel.dry.shape
    panel.apply()
    assert w.project.tracks[0].fx==dict(bass=4,mid=-2,treble=1)
    assert not w.project.tracks[1].fx
    w.undo()
    assert not w.project.tracks[0].fx
    w.activateWindow()
    w.view.setFocus()
    QApplication.processEvents()
    audio = next(s.audio for s in w.project.sources if s.audio)
    current = len(w.project.tracks)
    QTest.keyClick(w.view,Qt.Key_T,Qt.ControlModifier)
    assert w.view.cutting
    pos = QPoint(LEFT+240,HEADER+28)
    QTest.mouseMove(w.view,pos)
    assert w.view.guide
    QTest.mouseClick(w.view,Qt.LeftButton,pos=pos)
    assert len(w.project.tracks)==current+1
    QTest.keyClick(w.view,Qt.Key_Escape)
    assert not w.view.cutting
    assert QWidget.cursor(w.view).shape()==Qt.SizeHorCursor
    w.duplicate()
    w.mute_clip()
    w.menus.history_items()
    w.menus.history.actions()[2].trigger()
    assert len(w.undo_stack)==1 and len(w.redo_stack)==2
    QTest.keyClick(w.view,Qt.Key_Z,Qt.ControlModifier)
    assert not w.dirty and not w.undo_stack and w.view.index==0
    w.seek(0)
    w.split()
    assert len(errors)==1 and len(w.redo_stack)==3
    QTest.keyClick(w.view,Qt.Key_Y,Qt.ControlModifier)
    assert w.view.index==1 and w.dirty
    w.mute_clip()
    assert not w.redo_stack
    w.dirty = False
    w.new()
    w.add_files([str(audio)])
    w.undo()
    assert not w.project and not w.dirty
    w.redo()
    assert w.project and w.dirty
    w.dirty = False
    print(path, "OK")


if __name__=="__main__":
    if len(sys.argv)<2:
        sys.exit("Indica almeno un progetto di prova con audio e prima traccia estesa.")
    app = QApplication([])
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    with tempfile.TemporaryDirectory() as work:
        w = Editor()
        w.settings = QSettings(str(Path(work)/"test.ini"),QSettings.IniFormat)
        w.resize(1210,837)
        w.show()
        for name in sys.argv[1:]:
            check(w,Path(name))
        w.close()
