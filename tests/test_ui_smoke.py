"""Doorloopt de app zonder scherm: release maken, scan verwerken, tekst lezen en velden opslaan."""
import os
import shutil
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from cdartwork import inlay  # noqa: E402
from cdartwork.config import Settings  # noqa: E402
from cdartwork.project import Release  # noqa: E402
from tests.test_core import make_scan  # noqa: E402


def wait(app, cond, timeout=120):
    t = time.time()
    while time.time() - t < timeout:
        app.processEvents()
        if cond():
            return True
        time.sleep(0.05)
    return False


def test_full_flow(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    app = QApplication.instance() or QApplication([])
    from cdartwork.ui import theme
    from cdartwork.ui.main_window import MainWindow
    from cdartwork.project import Project
    theme.apply(app)
    s = Settings()
    s.archive_root = str(tmp_path / "archief")
    s.save()
    w = MainWindow()
    w.resize(1360, 860)
    w.show()
    prj = Project.create(tmp_path / "archief", Release(artist="Lotte Verbeek", title="Havenlicht", year="2003"),
                         "single", 2, True, False)
    w.load_project(prj.folder, prj)
    assert w.stack.currentIndex() == 1 and w.scan_tab.list.count() == 4
    # twee onderdelen 'scannen' door een originele scan klaar te zetten
    for p in prj.parts[:2]:
        make_scan(prj.original(p), 3.0, dpi=300)
        prj.state(p).status = "processing"
        w.enqueue_process(p)
    assert wait(app, lambda: not w.pending and w.worker.pending() == 0 and len(w.discogs_map) == 2)
    for p in prj.parts[:2]:
        assert prj.state(p).status in ("ok", "check")
        assert prj.archive(p).exists()
        assert prj.state(p).ocr_status == "none"  # tekst wordt pas op aanvraag gelezen
    assert len(list((prj.folder / "Discogs").glob("*.jpg"))) == 2
    w.scan_tab.list.setCurrentRow(0)
    w.scan_tab.grab().save(str(tmp_path / "scan.png"))
    # akkoord na controle: een onderdeel met waarschuwing wordt groen
    st0 = prj.state(prj.parts[0])
    st0.status, st0.warnings = "check", ["testwaarschuwing"]
    w.scan_tab.refresh(prj.parts[0].id)
    assert not w.scan_tab.accept_btn.isHidden()
    w.scan_tab.accept_btn.click()
    assert st0.status == "ok" and st0.checked and w.scan_tab.accept_btn.isHidden()
    assert "(akkoord)" in w.scan_tab.checks.text()
    # tabblad 2: per bron op aanvraag de tekst lezen, velden opslaan
    w.set_tab(2)
    app.processEvents()
    tab = w.fields_tab
    assert tab.src_list.count() == 2
    for i in range(tab.src_list.count()):
        tab.src_list.setCurrentRow(i)
        tab.read_selected()
        assert wait(app, lambda: not w.pending, 5)
    tab.grab().save(str(tmp_path / "fields.png"))
    out = os.environ.get("CDAW_SHOTS")
    if out:
        for f in ("scan.png", "fields.png"):
            shutil.copy(tmp_path / f, os.path.join(out, f))
    assert all(prj.state(p).ocr_status == "read" for p in prj.parts[:2])
    tab.save()
    assert inlay.fields_txt_path(prj).exists()
    # alle gescande bronnen gelezen: volledige export kan zonder waarschuwing
    w.export()
    assert wait(app, lambda: prj.text_file().exists(), 5)
    txt = prj.text_file().read_text(encoding="utf-8")
    assert "== Booklet voorkant ==" in txt and "Havenlicht" in txt and "NIET GECONTROLEERD" not in txt
    # verwijderen en terugzetten
    w.delete_part(prj.parts[0])
    assert len(prj.parts) == 3
    w.undo_delete()
    assert len(prj.parts) == 4 and prj.archive(prj.parts[0]).exists()
    w.close()
