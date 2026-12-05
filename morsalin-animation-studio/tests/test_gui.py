"""Desktop window smoke test (runs without a screen)."""
import os, sys
from pathlib import Path
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
QtWidgets = pytest.importorskip("PySide6.QtWidgets")


@pytest.fixture(scope="module")
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def test_window_story_flow(app, tmp_path):
    from studio.gui.main_window import MainWindow
    from studio.project import Project
    w = MainWindow()
    w.title.setText("GUI Test")
    w.story.setPlainText((ROOT / "examples" / "demo_story.txt").read_text(encoding="utf-8"))
    w.generate()
    assert w.table.rowCount() == 8
    assert w.table.cellWidget(4, 1).currentData() == "hero"
    assert w.sb_label.pixmap() is not None and not w.sb_label.pixmap().isNull()
    # edit a scene in the table, add/move/delete, save, reopen
    w.table.cellWidget(0, 2).setCurrentText("run")
    w.add_scene()
    assert w.table.rowCount() == 9
    w.table.selectRow(8)
    w.del_scene()
    assert w.table.rowCount() == 8
    w.lang.setCurrentIndex(1)                     # Bangla -> only Bangla voices (Edge + Piper)
    assert all(("bn-" in w.narrator.itemData(i)) or w.narrator.itemData(i).startswith("bn_") for i in range(w.narrator.count()))
    w.lang.setCurrentIndex(0)
    w.collect()
    w.project.save(tmp_path / "gui_test")
    w2 = MainWindow()
    w2.project = Project.load(tmp_path / "gui_test")
    w2.populate()
    assert w2.title.text() == "GUI Test" and w2.table.cellWidget(0, 2).currentText() == "run"
    for ww in (w, w2):
        ww.close()


def test_idea_mode(app):
    from studio.gui.main_window import MainWindow
    w = MainWindow()
    w.mode.setCurrentIndex(1)
    w.story.setPlainText("a bunny shares flowers with a puppy")
    w.generate()
    assert w.table.rowCount() >= 5 and "flower" in w.story.toPlainText()
    w.close()


def test_dialogs(app):
    from studio.gui.dialogs import CharacterDialog, EnvironmentDialog
    from studio.assets import get_asset
    c = CharacterDialog(None, get_asset("character", "kiko")).value()
    assert c["name"] == "Kiko" and c["voices"]["edge_bn"].startswith("bn-") and c["id"] == "kiko"
    e = EnvironmentDialog(None, get_asset("environment", "forest_meadow")).value()
    assert e["type"] == "forest" and e["id"] == "forest_meadow"
