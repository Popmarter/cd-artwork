"""Deel 3: inlay-tekst en Discogs-identificatievelden."""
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
    ("DDD · ℗ & © 1998 Kadegeluid. Distributie: Golfslag", [0.1, 0.8, 0.8, 0.83], False),
    ("Distributie (GD 9834). Made in Holland. LC 04321 ·", [0.1, 0.83, 0.8, 0.86], False),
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
    st.ocr_status = "read" if approved else "none"


@pytest.fixture
def prj(tmp_path):
    prj = Project.create(tmp_path, Release(artist="De Kaden", title="Havenlicht", label="Kadegeluid",
                                           catno="KG 0142-2", ean="8712345678906"), "single", 2, True, False)
    back = next(p for p in prj.parts if p.kind == "inlay_back")
    write_ocr(prj, back, BACK_LINES)
    prj.save()
    return prj


def test_fields_from_inlay(prj):
    fields = inlay.extract(prj)
    v = {f.name: f.value for f in fields}
    assert v["Barcode"] == "8712345678906" and v["Label Code"] == "LC 04321"
    assert v["Rights Society"] == "BIEM/STEMRA" and v["SPARS Code"] == "DDD"
    assert v["Distribution Code"] == "GD 9834"
    assert v["Depósito Legal"] == ""
    assert next(f for f in fields if f.name == "Barcode").key
    assert [f.name for f in fields] == ["Barcode", "Label Code", "Rights Society", "SPARS Code", "Price Code",
                                        "Distribution Code", "Depósito Legal"]


def test_inlay_text_sections(prj):
    assert inlay.inlay_ready(prj)
    txt = inlay.build_inlay_text(prj)
    assert txt.index("== Rug links ==") < txt.index("== Rug rechts ==") < txt.index("== Achterkant ==")
    assert "1 Havenlicht 3:42" in txt and "8712345678906" in txt
    out = inlay.write_inlay_text(prj)
    assert out.name == "Havenlicht - inlay.txt" and out.read_bytes().count(b"\r\n") > 5


def test_fields_txt_and_edits(prj):
    fields = inlay.current(prj)
    out = inlay.write_fields(prj, fields)
    txt = out.read_text(encoding="utf-8")
    assert "Barcode: 8712345678906" in txt and "Label Code: LC 04321" in txt
    assert "Distribution Code: GD 9834" in txt
    assert "Depósito Legal" not in txt  # geen waarde gevonden
    assert txt.strip().endswith("printed on the Back Inlay (Tray Card).")
    f2 = inlay.current(prj)
    next(f for f in f2 if f.name == "Rights Society").value  # bestaat nog steeds
    edited = next(f for f in fields if f.name == "SPARS Code")
    edited.value = "ADD"
    out = inlay.write_fields(prj, fields)
    f3 = inlay.current(prj)
    assert next(f for f in f3 if f.name == "SPARS Code").value == "ADD"


def test_spanish_pressing_field(prj, tmp_path):
    from cdartwork.parts import Part
    booklet = next(p for p in prj.parts if p.kind == "booklet_cover")
    write_ocr(prj, booklet, [("Depósito Legal: B-33444-1998", [0.2, 0.2, 0.8, 0.3], False)])
    prj.release.es_pressing = True
    fields = inlay.current(prj)
    v = {f.name: f.value for f in fields}
    assert v["Depósito Legal"] == "B-33444-1998"
    out = inlay.write_fields(prj, fields)
    txt = out.read_text(encoding="utf-8")
    assert "Depósito Legal: B-33444-1998" in txt
    assert "Depósito Legal (Spanish pressings only)" in txt
    assert "an inner page of the Booklet" not in txt  # booklet_cover heeft zijn eigen naam
    assert "the Booklet front cover" in txt


def test_not_approved_and_spine(prj):
    from cdartwork.parts import Part
    spine = Part("spine", "Rug")
    prj.insert(spine, len(prj.parts))
    write_ocr(prj, spine, [("KG 0142-2 · PM 520", [0.1, 0.0, 0.9, 1.0], True)], approved=False)
    assert not inlay.inlay_ready(prj)
    fields = inlay.extract(prj)
    assert next(f for f in fields if f.name == "Price Code").value == "PM 520"
    assert any(ln.section == "Rug" for ln in inlay.source_lines(prj))


def test_price_code_py_prefix(tmp_path):
    """"PY" (o.a. Polydor/BMG Ariola) is net zo'n prijscode-voorvoegsel als PM/PD/PL/MC/TB."""
    from cdartwork.parts import Part
    prj = Project.create(tmp_path, Release(artist="X", title="Y"), "single", 1, True, False)
    spine = Part("spine", "Rug")
    prj.insert(spine, len(prj.parts))
    write_ocr(prj, spine, [("577311-2  PY 940", [0.1, 0.0, 0.9, 1.0], True)])
    fields = inlay.extract(prj)
    assert next(f for f in fields if f.name == "Price Code").value == "PY 940"


def test_label_code_in_parentheses(tmp_path):
    """„LC" staat op sommige hoezen los tussen haakjes van het cijfer: "(LC) 5896"."""
    from cdartwork.parts import Part
    prj = Project.create(tmp_path, Release(artist="Joan Baez", title="Ring Them Bells"), "single", 1, True, False)
    spine = Part("spine", "Rug")
    prj.insert(spine, len(prj.parts))
    write_ocr(prj, spine, [("(LC) 5896 STEREO DDD", [0.1, 0.0, 0.9, 1.0], True)])
    fields = inlay.extract(prj)
    assert next(f for f in fields if f.name == "Label Code").value == "LC 5896"


def test_barcode_with_ocr_noise_between_digit_groups(tmp_path):
    """OCR leest de kleine markeringen tussen cijfergroepen van een streepjescode soms als
    aanhalingstekens: 5099920467227 (kloppend EAN-13) mag dan niet verloren gaan, ook niet
    als er vlak ervoor nog een ander (niet-EAN) cijferreeksje in dezelfde tekst staat."""
    from cdartwork.parts import Part
    prj = Project.create(tmp_path, Release(artist="Crowded House", title="Woodface"), "single", 1, True, False)
    spine = next(p for p in prj.parts if p.kind == "spine") if any(p.kind == "spine" for p in prj.parts) else None
    if spine is None:
        spine = Part("spine", "Rug")
        prj.insert(spine, len(prj.parts))
    write_ocr(prj, spine, [
        ("20 4672 2", [0.1, 0.1, 0.9, 0.2], False),
        ('5"099920"467227', [0.1, 0.2, 0.9, 0.3], False),
    ])
    fields = inlay.extract(prj)
    assert next(f for f in fields if f.name == "Barcode").value == "5099920467227"


def test_fields_tab_ui(prj, tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    app = QApplication.instance() or QApplication([])
    from cdartwork.ui.main_window import MainWindow
    w = MainWindow()
    w.load_project(prj.folder, prj)
    w.set_tab(2)
    app.processEvents()
    tab = w.fields_tab
    assert tab.edits["Barcode"].text() == "8712345678906"
    tab.edits["Rights Society"].setText("STEMRA")
    tab.save()
    txt = inlay.fields_txt_path(prj).read_text(encoding="utf-8")
    assert "Rights Society: STEMRA" in txt and "Label Code: LC 04321" in txt
    assert "Depósito Legal" not in tab.edits  # niet getoond zonder Spaanse persing
    assert "Velden gevuld" in tab.status_text()
    w.close()
