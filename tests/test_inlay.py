"""Deel 3: inlay-tekst en Discogs-velden."""
import json
import os

import pytest

from cdartwork import inlay
from cdartwork.project import Project, Release

BACK_LINES = [
    # (tekst, bbox, verticaal)
    ("DE KADEN · HAVENLICHT · KG 0142-2", [0.01, 0.1, 0.05, 0.9], True),
    ("DE KADEN Havenlicht", [0.1, 0.05, 0.6, 0.1], False),
    ("1 Havenlicht 3:42", [0.1, 0.12, 0.4, 0.15], False),
    ("2 Noorderzon 4.05", [0.1, 0.15, 0.4, 0.18], False),
    ("Geproduceerd door Mila Verbeek. Opgenomen en", [0.1, 0.3, 0.9, 0.33], False),
    ("gemixt door Joris Taal in Studio Kade, Amsterdam.", [0.1, 0.33, 0.9, 0.36], False),
    ("Foto's: Sam", [0.1, 0.36, 0.3, 0.39], False),
    ("Hoek. Ontwerp: Atelier Golf.", [0.1, 0.39, 0.5, 0.42], False),
    ("DDD · ℗ & © 1998 Kadegeluid. Distributie: Golfslag", [0.1, 0.8, 0.8, 0.83], False),
    ("Distributie. Made in Holland. LC 04321 ·", [0.1, 0.83, 0.8, 0.86], False),
    ("BIEM/STEMRA. Alle rechten voorbehouden.", [0.1, 0.86, 0.8, 0.89], False),
    ("DE KADEN · HAVENLICHT · KG 0142-2", [0.95, 0.1, 0.99, 0.9], True),
]


def write_ocr(prj, part, lines, approved=True):
    text, out, pos = "", [], 0
    for i, (t, bbox, vert) in enumerate(lines):
        if i:
            text += "\n"
            pos += 1
        out.append({"text": t, "bbox": bbox, "vertical": vert, "start": pos, "end": pos + len(t), "words": []})
        text += t
        pos += len(t)
    p = prj.ocr_file(part)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"text": text, "lines": out, "doubts": []}), encoding="utf-8")
    st = prj.state(part)
    st.status = "ok"
    st.ocr_status = "approved" if approved else "review"


@pytest.fixture
def prj(tmp_path):
    prj = Project.create(tmp_path, Release(artist="De Kaden", title="Havenlicht", label="Kadegeluid",
                                           catno="KG 0142-2", ean="8712345678906"), "single", 2, True, False)
    back = next(p for p in prj.parts if p.kind == "inlay_back")
    write_ocr(prj, back, BACK_LINES)
    prj.save()
    return prj


def test_fields_from_inlay(prj):
    fields, tracks = inlay.extract(prj)
    v = {f.name: f.value for f in fields}
    assert v["Barcode"] == "8712345678906" and v["Label Code"] == "LC 04321"
    assert v["Rights Society"] == "BIEM/STEMRA" and v["SPARS Code"] == "DDD"
    assert v["Country"] == "Netherlands" and v["Released"] == "1998"
    assert v["Phonographic Copyright (p)"] == "Kadegeluid" and v["Copyright (c)"] == "Kadegeluid"
    assert v["Producer"] == "Mila Verbeek" and v["Recorded By"] == "Joris Taal" and v["Mixed By"] == "Joris Taal"
    assert v["Recorded At"] == "Studio Kade" and v["Photography By"] == "Sam Hoek" and v["Design"] == "Atelier Golf"
    assert v["Distributed By"] == "Golfslag Distributie"
    assert v["Catalog#"] == "KG 0142-2" and next(f for f in fields if f.name == "Catalog#").how == "staat op de rug"
    assert v["Genre"] == "" and v["Matrix / Runout"] == ""
    assert [(t.position, t.title, t.duration) for t in tracks] == [("1", "Havenlicht", "3:42"), ("2", "Noorderzon", "4:05")]
    assert next(f for f in fields if f.name == "Barcode").key


def test_inlay_text_sections(prj):
    assert inlay.inlay_ready(prj)
    txt = inlay.build_inlay_text(prj)
    assert txt.index("== Rug links ==") < txt.index("== Rug rechts ==") < txt.index("== Achterkant ==")
    assert "1 Havenlicht 3:42" in txt and "8712345678906" in txt
    out = inlay.write_inlay_text(prj)
    assert out.name == "Havenlicht - inlay.txt" and out.read_bytes().count(b"\r\n") > 5


def test_fields_txt_and_edits(prj):
    fields, tracks = inlay.current(prj)
    next(f for f in fields if f.name == "Genre").value = "Rock"
    out = inlay.write_fields(prj, fields, tracks)
    txt = out.read_text(encoding="utf-8")
    assert "Barcode: 8712345678906" in txt and "Genre: Rock" in txt and "1 | Havenlicht | 3:42" in txt
    assert "Matrix / Runout" not in txt.split("== Zoeksleutels ==")[0]  # lege velden niet in de txt
    assert "== Zoeksleutels ==" in txt
    f2, _ = inlay.current(prj)  # aanpassing blijft bewaard
    assert next(f for f in f2 if f.name == "Genre").value == "Rock"


def test_not_approved_and_spine(prj):
    from cdartwork.parts import Part
    spine = Part("spine", "Rug")
    prj.insert(spine, len(prj.parts))
    write_ocr(prj, spine, [("KG 0142-2 · PM 520", [0.1, 0.0, 0.9, 1.0], True)], approved=False)
    assert not inlay.inlay_ready(prj)
    fields, _ = inlay.extract(prj)
    assert next(f for f in fields if f.name == "Price Code").value == "PM 520"
    assert any(ln.section == "Rug" for ln in inlay.source_lines(prj))


def test_fields_tab_ui(prj, tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    app = QApplication.instance() or QApplication([])
    from cdartwork.ui.main_window import MainWindow
    w = MainWindow()
    w.load_project(prj.folder, prj)
    w.set_tab(3)
    app.processEvents()
    tab = w.fields_tab
    assert tab.edits["Barcode and Other Identifiers|Barcode"].text() == "8712345678906"
    tab.edits["Release|Genre"].setText("Rock")
    tab.save()
    txt = inlay.fields_txt_path(prj).read_text(encoding="utf-8")
    assert "Genre: Rock" in txt and "Label Code: LC 04321" in txt
    assert "Velden gevuld" in tab.status_text()
    w.close()
