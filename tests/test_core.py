import json
from pathlib import Path

import cv2
import numpy as np
import pytest
from PIL import Image

from cdartwork import imaging
from cdartwork.export import UNCHECKED, build_text, export_txt
from cdartwork.parts import checklist, next_spread
from cdartwork.project import ARCH, ORIG, Project, Release
from cdartwork.textnorm import normalize


def make_scan(path: Path, angle: float, w_mm=120.0, h_mm=120.0, dpi=300, bed=(260, 160), corner_round=0):
    """Zwarte glasplaat met een gekleurd artwork op een bekende hoek."""
    px = lambda mm: int(round(mm / 25.4 * dpi))
    W, H = px(bed[0]), px(bed[1])
    canvas = np.full((H, W, 3), 8, np.uint8)
    aw, ah = px(w_mm), px(h_mm)
    art = np.zeros((ah, aw, 3), np.uint8)
    art[:] = (240, 200, 120)
    art[ah // 2:] = (30, 70, 140)
    cv2.circle(art, (aw // 2, ah // 2), aw // 6, (255, 90, 50), -1)
    cv2.putText(art, "TEST", (20, 60), cv2.FONT_HERSHEY_SIMPLEX, 2, (10, 20, 40), 4)
    cv2.putText(art, "Havenlicht 3:42", (20, 150), cv2.FONT_HERSHEY_DUPLEX, 1.6, (10, 20, 40), 2)
    if corner_round:
        m = np.zeros((ah, aw), np.uint8)
        r = corner_round
        cv2.rectangle(m, (r, 0), (aw - r, ah), 255, -1)
        cv2.rectangle(m, (0, r), (aw, ah - r), 255, -1)
        for cx, cy in ((r, r), (aw - r, r), (r, ah - r), (aw - r, ah - r)):
            cv2.circle(m, (cx, cy), r, 255, -1)
        art[m == 0] = (8, 8, 8)
    # artwork op het bed plaatsen en draaien rond zijn eigen middelpunt
    big = np.full((H, W, 3), 8, np.uint8)
    x0, y0 = (W - aw) // 2, (H - ah) // 2
    big[y0:y0 + ah, x0:x0 + aw] = art
    M = cv2.getRotationMatrix2D((W / 2, H / 2), angle, 1.0)
    rot = cv2.warpAffine(big, M, (W, H), flags=cv2.INTER_LINEAR, borderValue=(8, 8, 8))
    Image.fromarray(rot).save(path, dpi=(dpi, dpi), compression="tiff_lzw")
    return aw, ah


@pytest.mark.parametrize("angle", [0.0, 2.4, -6.2, 12.0])
def test_deskew_crop_border(tmp_path, angle):
    src = tmp_path / "orig.tif"
    aw, ah = make_scan(src, angle)
    out = tmp_path / "arch.tif"
    res = imaging.process(src, out, border_px=3, expected_mm=(120, 120))
    # gemeten hoek moet de hoek van de scan opheffen
    assert abs(abs(res.angle) - abs(angle)) < 0.3, res.angle
    img = np.asarray(Image.open(out).convert("RGB"))
    h, w = img.shape[:2]
    assert abs((w - 6) - aw) <= 4 and abs((h - 6) - ah) <= 4, (w, h, aw, ah)
    # exact 3 px wit rondom
    for edge in (img[:3], img[-3:], img[:, :3], img[:, -3:]):
        assert (edge == 255).all()
    # direct binnen de rand geen zwarte achtergrond meer
    inner = img[3:-3, 3:-3]
    dark = (inner.max(axis=2) < 30)
    assert dark.mean() < 0.002, dark.mean()
    # donkere delen van het artwork blijven behouden (onderhelft is donkerblauw)
    low = inner[int(inner.shape[0] * 0.85), 10:int(inner.shape[1] * 0.25)]
    assert (np.abs(low.astype(int) - [30, 70, 140]).max(axis=1) < 25).mean() > 0.95
    # recht: de bovenste rij binnen de rand is overal artwork (niet wit en niet zwart)
    assert (inner[1, 5:-5].max(axis=1) > 60).mean() > 0.97
    assert Image.open(out).info.get("dpi")[0] == pytest.approx(300, abs=1)
    if abs(angle) > 5:
        assert any("Hoek" in x for x in res.warnings)


def test_rounded_corners_become_white(tmp_path):
    src = tmp_path / "o.tif"
    make_scan(src, 1.5, corner_round=40)
    out = tmp_path / "a.tif"
    imaging.process(src, out, border_px=3)
    img = np.asarray(Image.open(out).convert("RGB"))
    corner = img[3:10, 3:10]  # straal 40 px: de hoek is ruim 11 px diep wit
    assert (corner.min(axis=2) > 245).mean() > 0.95


def test_size_warning(tmp_path):
    src = tmp_path / "o.tif"
    make_scan(src, 0.0, w_mm=151, h_mm=118)
    res = imaging.process(src, tmp_path / "a.tif", expected_mm=(120, 120))
    assert any("wijkt af" in x for x in res.warnings)
    res2 = imaging.process(src, tmp_path / "b.tif", expected_mm=(151, 118))
    assert not [x for x in res2.warnings if "dpi" not in x]


def test_discogs_jpeg(tmp_path):
    src = tmp_path / "o.tif"
    make_scan(src, 0.0, dpi=600)
    imaging.process(src, tmp_path / "a.tif")
    info = imaging.discogs_jpeg(tmp_path / "a.tif", tmp_path / "01 Booklet voorkant.jpg", long_side=1600)
    im = Image.open(tmp_path / "01 Booklet voorkant.jpg")
    assert im.format == "JPEG" and max(im.size) == 1600 and min(im.size) >= 150
    assert info["bytes"] <= 4_000_000
    assert "exif" not in im.info


def test_checklist_counts():
    assert len([p for p in checklist("stapled", 12, inlay=False)]) == 7
    labels = [p.label for p in checklist("stapled", 8)]
    assert labels == ["Booklet voorkant", "Booklet p. 02–03", "Booklet p. 04–05", "Booklet p. 06–07",
                      "Booklet achterkant", "Inlay achterkant", "Inlay binnenkant"]
    assert len(checklist("folded4", 4, inlay=False)) == 3
    sp, pos = next_spread(checklist("stapled", 8))
    assert sp.label == "Booklet p. 08–09" and pos == 4


def test_project_delete_undo_renumber(tmp_path):
    prj = Project.create(tmp_path, Release(artist="Lotte Verbeek", title="Havenlicht", year="2003", catno="ZW 0117"),
                         "stapled", 8, True, False)
    assert prj.folder.name == "Lotte Verbeek - Havenlicht (2003) [ZW 0117]"
    p2 = prj.parts[1]
    for p in prj.parts[:3]:
        prj.original(p).write_bytes(b"x" + p.id.encode())
        prj.archive(p).write_bytes(b"y" + p.id.encode())
    assert prj.original(p2).name == "02 booklet p02-03.tif"
    undo = prj.delete(p2)
    assert not (prj.folder / ORIG / "02 booklet p02-03.tif").exists()
    assert prj.original(prj.parts[1]).name == "02 booklet p04-05.tif"
    assert any((prj.folder / "_verwijderd").rglob("*.tif"))
    prj.undo_delete(undo)
    assert prj.parts[1] is p2
    assert prj.original(p2).read_bytes() == b"x" + p2.id.encode()
    assert prj.archive(prj.parts[2]).name == "03 booklet p04-05.tif"
    again = Project.load(prj.folder)
    assert [p.label for p in again.parts] == [p.label for p in prj.parts]


def test_normalize():
    assert normalize("ﬁnal “quote” – ‘x’ café") == 'final "quote" - \'x\' café'
    assert normalize("geschre-\nven") == "geschreven"
    assert normalize("A -\nB") == "A -\nB"
    assert "℗" in normalize("℗ & © 2003")


def test_export(tmp_path):
    prj = Project.create(tmp_path, Release(artist="A", title="T", year="2003"), "single", 2, True, False)
    a, b = prj.parts[2], prj.parts[3]
    for p, txt, st in ((a, "1. Havenlicht 3:42", "approved"), (b, "Credits “x”", "review")):
        prj.state(p).status = "ok"
        prj.state(p).ocr_status = st
        prj.ocr_file(p).write_text(json.dumps({"text": txt}), encoding="utf-8")
    t = build_text(prj)
    assert "== Inlay achterkant ==\n1. Havenlicht 3:42" in t
    assert f"== Inlay binnenkant == {UNCHECKED}" in t and 'Credits "x"' in t
    out = export_txt(prj)
    raw = out.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf") and b"\r\n" in raw
    export_txt(prj)
    assert any((prj.folder / "Tekst" / "_vervangen").iterdir())


def test_archive_root_default_and_migration(tmp_path, monkeypatch):
    import json as _json
    from cdartwork import config
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    assert "Documents" not in config.default_archive_root()
    (tmp_path / "appdata" / "CD Artwork").mkdir(parents=True)
    monkeypatch.setattr(config, "OLD_DEFAULT_ROOT", str(tmp_path / "Documents" / "CD Artwork"))
    config.Settings.path().write_text(_json.dumps({"archive_root": config.OLD_DEFAULT_ROOT}), encoding="utf-8")
    assert config.Settings.load().archive_root == config.default_archive_root()
    assert config.can_write(tmp_path / "nieuw")
    (tmp_path / "bestand.txt").write_text("x")
    assert not config.can_write(tmp_path / "bestand.txt" / "sub")  # een bestand kan geen map bevatten


def _cream_spread(dpi=150, angle=1.5):
    """Crème booklet (240 x 120 mm) rechtop op een witte klep: alleen een dun schaduwrandje en tekstregels."""
    import cv2
    from PIL import Image, ImageDraw
    mm = dpi / 25.4
    W, H = int(216 * mm), int(297 * mm)
    lid = np.full((H, W, 3), (238, 239, 240), np.uint8)
    pw, ph = int(120 * mm), int(240 * mm)
    paper = Image.new("RGB", (pw, ph), (241, 239, 233))
    d = ImageDraw.Draw(paper)
    for i in range(30):  # tekstregels dwars (het booklet ligt een kwartslag gedraaid)
        x = int(12 * mm + i * 3.2 * mm)
        if x > pw - 10 * mm:
            break
        d.rectangle([x, int(20 * mm), x + 2, int((60 + (i * 37) % 90) * mm)], fill=(40, 40, 40))
    d.line([(0, ph // 2), (pw, ph // 2)], fill=(225, 223, 218), width=1)  # vouw
    p = np.asarray(paper).copy()
    p[:, :2] = (226, 226, 226)  # schaduwrandjes van het papier
    p[:, -2:] = (226, 226, 226)
    p[-2:, :] = (226, 226, 226)
    x0, y0 = int(40 * mm), 0  # bovenkant tegen de rand van de glasplaat
    lid[y0:y0 + ph, x0:x0 + pw] = p
    M = cv2.getRotationMatrix2D((x0 + pw / 2, ph / 2), angle, 1.0)
    lid = cv2.warpAffine(lid, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    noise = np.random.default_rng(1).normal(0, 1.2, lid.shape)
    return np.clip(lid + noise, 0, 255).astype(np.uint8), dpi


def test_cream_paper_on_white_lid(tmp_path):
    from PIL import Image
    from cdartwork import imaging
    arr, dpi = _cream_spread()
    src = tmp_path / "spread.tif"
    Image.fromarray(arr).save(src, dpi=(dpi, dpi))
    r = imaging.process(src, tmp_path / "out.tif", expected_mm=(240, 120), orient=lambda img: 3)
    assert r.quarter == 3
    assert abs(r.size_mm[0] - 240) < 4 and abs(r.size_mm[1] - 120) < 4, r.size_mm
    assert abs(abs(r.angle) - 1.5) < 0.4, r.angle
    assert any("papierranden" in w for w in r.warnings)
    assert any("150 dpi" in w for w in r.warnings)


def test_naps2_profile_problems(tmp_path, monkeypatch):
    from cdartwork import naps2
    monkeypatch.setenv("APPDATA", str(tmp_path))
    (tmp_path / "NAPS2").mkdir()
    (tmp_path / "NAPS2" / "profiles.xml").write_text(
        '<?xml version="1.0"?><ArrayOfScanProfile><ScanProfile><DisplayName>P</DisplayName>'
        '<Resolution>Dpi100</Resolution><BitDepth>C24Bit</BitDepth><AutoDeskew>true</AutoDeskew>'
        '<MaxQuality>true</MaxQuality></ScanProfile></ArrayOfScanProfile>', encoding="utf-8")
    probs = naps2.profile_problems("P")
    assert len(probs) == 2 and "100 dpi" in probs[0]
    assert naps2.profile_problems("bestaat-niet") == []


def test_missing_parts_after_delete():
    from cdartwork.parts import checklist, missing, position_for
    parts = checklist("stapled", 8, inlay=True)
    labels = [p.label for p in parts]
    assert missing(parts) == []
    del parts[1]  # Booklet p. 02–03
    del parts[-2:]  # inlay achter- en binnenkant
    gone = missing(parts)
    assert [p.label for p in gone] == ["Booklet p. 02–03", "Inlay achterkant", "Inlay binnenkant"]
    for p in gone:
        parts.insert(position_for(p, parts), p)
    assert [p.label for p in parts] == labels


def test_discogs_split_spread_with_border(tmp_path):
    from PIL import Image
    from cdartwork import imaging
    w, h = 2400, 1200  # spread met vouw iets rechts van het midden, al met 3 px archiefrand
    a = np.full((h, w, 3), 235, np.uint8)
    a[:, 1230:1233] = 150  # vouw
    a[100:200, 200:1000] = 30  # tekst op linkerpagina
    a[:3], a[-3:], a[:, :3], a[:, -3:] = 255, 255, 255, 255
    arch = tmp_path / "s.tif"
    Image.fromarray(a).save(arch)
    x = imaging.fold_x(arch, 3)
    assert abs(x - (1230 - 3)) <= 3
    for box in ((0, 0, x, h - 6), (x, 0, w - 6, h - 6)):
        out = tmp_path / f"{box[0]}.jpg"
        info = imaging.discogs_jpeg(arch, out, long_side=800, trim=3, border=3, box=box)
        j = np.asarray(Image.open(out).convert("L")).astype(int)
        assert max(info["size"]) == 800 and info["bytes"] < 4_000_000
        rand = np.concatenate([j[:3].ravel(), j[-3:].ravel(), j[:, :3].ravel(), j[:, -3:].ravel()])
        assert rand.mean() > 250 and rand.min() > 230  # wit, op wat JPEG-ruis bij de overgang na
        assert j[3:-3, 3:-3].mean() < 240  # binnen de rand staat het papier, geen extra wit
