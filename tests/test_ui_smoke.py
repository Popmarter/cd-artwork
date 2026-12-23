"""Doorloopt de app zonder scherm: project maken, scans verwerken, goedkeuren, afronden en opnieuw verwerken."""
import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from cdartwork.config import Settings  # noqa: E402
from cdartwork.parts import checklist  # noqa: E402
from tests.test_core import FakeDiscogs, make_scan  # noqa: E402


def wait(app, cond, timeout=120):
    t = time.time()
    while time.time() - t < timeout:
        app.processEvents()
        if cond():
            return True
        time.sleep(0.05)
    return False


def shot(w, name, tmp_path):
    QApplication.processEvents()
    out = os.environ.get("CDAW_SHOTS")
    w.grab().save(os.path.join(out or str(tmp_path), name))


def test_full_flow(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    app = QApplication.instance() or QApplication([])
    from cdartwork.ui import theme
    from cdartwork.ui.main_window import FINISH, HOME, NEW, SCAN, MainWindow
    theme.apply(app)
    s = Settings()
    s.archive_root = str(tmp_path / "archief")
    s.save()
    w = MainWindow()
    w.resize(1360, 860)
    w.show()
    assert w.stack.currentIndex() == HOME
    shot(w, "1-projecten-leeg.png", tmp_path)

    # nieuw project via het formulier
    w.new_project()
    assert w.stack.currentIndex() == NEW
    np_ = w.new_page
    assert not np_.link_box.isHidden() and np_.results.isHidden() and not np_.start.isEnabled()
    shot(w, "2-nieuw-project-koppelen.png", tmp_path)

    # Discogs koppelen: token, verbinden, map kiezen
    from cdartwork.ui.dialogs import DiscogsDialog
    monkeypatch.setattr("urllib.request.urlopen", FakeDiscogs())
    monkeypatch.setattr("time.sleep", lambda t, _s=time.sleep: _s(min(t, 0.05)))
    dlg = DiscogsDialog(w.s, w)
    assert not dlg.save_b.isEnabled()
    dlg.token.setText("geheim")
    dlg.connect_discogs()
    assert "bas t" in dlg.status.text() and dlg.folder.count() == 3
    dlg.folder.setCurrentIndex(1)
    dlg.show()
    shot(dlg, "2-koppelen.png", tmp_path)
    dlg.accept()
    assert Settings.load().discogs_ready and w.s.discogs_folder == 7
    np_.collection_changed()
    assert wait(app, lambda: np_.syncing is None and np_.results.count() == 2)
    assert not np_.start.isEnabled()  # eerst een cd uit de collectie kiezen
    np_.search.setText("bestaat niet")
    assert np_.results.count() == 0 and np_.release() is None
    np_.search.setText("weather")
    np_.results.setCurrentRow(0)
    np_.search.setText("")
    assert np_.release().title == "Weather With You"  # keuze blijft staan bij verder zoeken
    assert np_.pack_key() == "single" and "Automatisch gekozen" in np_.pack_why.text()  # Discogs: CD, Single
    shot(w, "2-automatisch.png", tmp_path)
    jewel = next(b for b in np_.packs.buttons() if b.property("key") == "jewel")
    jewel.click()  # zelf een andere verpakking kiezen blijft staan
    np_.search.setText("weather")
    assert np_.pack_key() == "jewel" and np_.pack_why.text() == "Zelf gekozen."
    np_.search.setText("")
    np_.pages.setValue(2)
    assert [c.isChecked() for c in np_.checks] == [True] * 5
    np_.checks[3].setChecked(False)  # inlay binnenkant is er niet
    shot(w, "2-nieuw-project.png", tmp_path)
    np_.start.click()
    assert w.stack.currentIndex() == SCAN
    prj = w.prj
    assert [p.label for p in prj.parts] == ["Booklet voorkant", "Booklet achterkant", "Inlay achterkant",
                                            "Disc (label)"]
    assert prj.folder.name == "Crowded House - Weather With You (1993) [CID 573]"
    assert prj.release.discogs_id == "13" and prj.release.label == "Island Records"
    shot(w, "3-scannen.png", tmp_path)

    # 'scannen': originele scans klaarzetten en verwerken
    for p in prj.parts:
        mm = p.expected_mm
        make_scan(prj.original(p), 2.0, dpi=300, w_mm=mm[0], h_mm=mm[1])
        w.enqueue_process(p)
    assert wait(app, lambda: not w.pending and w.worker.pending() == 0 and len(w.outputs) == 4)
    assert all(prj.state(p).status == "review" for p in prj.parts)
    assert sorted(f.name for f in (prj.folder / "3 FLAC-tags").glob("*.jpg")) == [
        "01 Booklet achterkant.jpg", "back.jpg", "cover.jpg", "disc.jpg"]
    assert len(list((prj.folder / "4 Discogs").glob("*.jpg"))) == 4
    w.show_scan(prj.parts[0].id)
    app.processEvents()
    assert w.scan_page.modes.currentIndex() == 2  # controle
    assert "Rechtgezet" in w.scan_page.actions_l.itemAt(1).layout().itemAt(1).layout().itemAt(0).widget().text()
    shot(w, "4-controle.png", tmp_path)

    # goedkeuren tot het einde
    for _ in prj.parts:
        w.scan_page.approve()
        app.processEvents()
    assert prj.finished and w.stack.currentIndex() == FINISH
    shot(w, "5-afronden.png", tmp_path)

    # verwijderen en terugzetten
    w.show_scan(prj.parts[1].id)
    w.delete_part(prj.parts[1])
    assert len(prj.parts) == 3
    w.undo_delete()
    assert len(prj.parts) == 4 and prj.archive(prj.parts[1]).exists()

    # projectenlijst en opnieuw verwerken
    w.show_home()
    assert w.home.projects.table.rowCount() == 1
    shot(w, "1-projecten.png", tmp_path)
    w.reprocess_project(prj.folder)
    assert wait(app, lambda: not w.pending and w.worker.pending() == 0)
    assert prj.finished
    w.show_home(page=1)
    shot(w, "6-standaardacties.png", tmp_path)
    w.close()


def test_checklist_used_by_new_project():
    assert len(checklist("jewel", 2)) == 5
