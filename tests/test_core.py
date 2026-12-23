import json
from pathlib import Path

import cv2
import numpy as np
import pytest
from PIL import Image

from cdartwork import imaging
from cdartwork.parts import checklist, next_spread
from cdartwork.project import ORIG, Project, Release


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
    labels = [p.label for p in checklist("jewel", 8)]
    assert labels == ["Booklet voorkant", "Booklet p. 02–03", "Booklet p. 04–05", "Booklet p. 06–07",
                      "Booklet achterkant", "Inlay achterkant", "Inlay binnenkant", "Disc (label)"]
    assert len(checklist("jewel", 12, disc=False)) == 9
    assert [p.kind for p in checklist("jewel", 4, disc=False)] == ["booklet_cover", "booklet_spread",
                                                                  "booklet_back", "inlay_back", "inlay_inside"]
    assert [p.kind for p in checklist("slim")] == ["booklet_cover", "booklet_back", "disc"]
    assert [p.label for p in checklist("digipak", 0, disc=False)] == [
        "Digipak voorkant", "Digipak achterkant", "Digipak binnenkant links", "Digipak binnenkant rechts"]
    assert [p.kind for p in checklist("sleeve")] == ["sleeve_front", "sleeve_back", "disc"]
    assert [p.kind for p in checklist("single")] == ["single_outer", "single_inside", "disc"]
    sp, pos = next_spread(checklist("jewel", 8))
    assert sp.label == "Booklet p. 08–09" and pos == 4


def test_project_delete_undo_renumber(tmp_path):
    prj = Project.create(tmp_path, Release(artist="Lotte Verbeek", title="Havenlicht", year="2003", catno="ZW 0117"),
                         checklist("jewel", 8))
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


# ---------------------------------------------------------------- standaardacties

def test_dust_removed_details_kept():
    img = np.full((400, 400, 3), 200, np.uint8)
    img[100, 100] = 0  # stofje van 1 px
    img[200:202, 300:302] = 255 - 200  # stofje van 2 x 2 px
    cv2.circle(img, (300, 100), 6, (20, 20, 20), -1)  # punt van ruim 0,5 mm: blijft staan
    cv2.putText(img, "Lk", (40, 320), cv2.FONT_HERSHEY_SIMPLEX, 3, (10, 10, 10), 6)  # tekst blijft heel
    out, n = imaging.remove_dust(img, 600)
    assert n == 2
    assert out[100, 100].min() > 150 and out[200, 300].min() > 150
    assert out[100, 300].max() < 60
    assert np.array_equal(out[250:340, 30:200], img[250:340, 30:200])


def test_process_reports_actions(tmp_path):
    src = tmp_path / "o.tif"
    make_scan(src, 2.0, dpi=600)
    res = imaging.process(src, tmp_path / "a.tif", expected_mm=(120, 120),
                          enhance_opts={"do_descreen": True, "do_dust": True})
    names = [a[0] for a in res.actions]
    assert names == ["Rechtgezet", "Bijgesneden op de rand", "Ontrasterd", "Stof en vlekjes"]
    assert "klopt met het formaat" in res.actions[1][1]
    assert "2,0" in res.actions[0][1]


def test_old_project_migrates(tmp_path):
    folder = tmp_path / "Oud - Project"
    for d in ("01 Origineel", "02 Archief", "Discogs", "Tekst/ocr"):
        (folder / d).mkdir(parents=True)
    (folder / "01 Origineel" / "01 booklet voorkant.tif").write_bytes(b"x")
    data = {"release": {"artist": "Oud", "title": "Project", "ean": "123", "tracklist": [], "es_pressing": False},
            "parts": [{"id": "a1", "kind": "booklet_cover", "label": "Booklet voorkant"},
                      {"id": "b2", "kind": "inlay_back", "label": "Inlay achterkant"}],
            "states": {"a1": {"status": "check", "base": "01 booklet voorkant", "sha256": "abc", "ocr_status": "read"},
                       "b2": {"status": "ok", "base": "02 inlay achterkant", "sha256": "def", "checked": True}}}
    (folder / "project.json").write_text(json.dumps(data), encoding="utf-8")
    prj = Project.load(folder)
    assert (folder / "1 Originelen" / "01 booklet voorkant.tif").exists()
    assert not (folder / "01 Origineel").exists() and (folder / "4 Discogs").is_dir() and (folder / "3 FLAC-tags").is_dir()
    assert prj.state(prj.parts[0]).status == "review" and prj.state(prj.parts[1]).status == "ok"
    assert prj.release.packaging == "jewel"
    prj.save()


def test_outputs_flac_and_discogs(tmp_path):
    from cdartwork import pipeline
    from cdartwork.config import Settings
    s = Settings()
    prj = Project.create(tmp_path, Release(artist="A", title="T"), checklist("jewel", 2))
    # voorkant, achterkant booklet, inlay achter, inlay binnen, disc
    for p in prj.parts[:3] + prj.parts[4:]:
        make_scan(prj.original(p), 1.0, dpi=300, w_mm=p.expected_mm[0], h_mm=p.expected_mm[1])
        pipeline.process_part(prj, p, s)
        assert prj.state(p).status == "review"
    out = pipeline.rebuild_outputs(prj, s)
    flac = sorted(f.name for f in (prj.folder / "3 FLAC-tags").glob("*.jpg"))
    assert flac == ["01 Booklet achterkant.jpg", "back.jpg", "cover.jpg", "disc.jpg"]
    disc = sorted(f.name for f in (prj.folder / "4 Discogs").glob("*.jpg"))
    assert disc[0] == "01 Booklet voorkant.jpg" and disc[1] == "02 Inlay achterkant.jpg" and len(disc) == 4
    for f in (prj.folder / "3 FLAC-tags").glob("*.jpg"):
        assert f.stat().st_size <= s.flac_max_bytes
    again = pipeline.rebuild_outputs(prj, s)
    assert all(i.get("cached") for i in again["flac"] + again["discogs"])
    pipeline.approve(prj, prj.parts[0])
    pipeline.process_part(prj, prj.parts[0], s, keep_approved=True)
    assert prj.state(prj.parts[0]).status == "ok"
    assert len(out["flac"]) == 4


def make_disc(path, angle, dpi=300):
    """Nep-disc: lichte achtergrond, doorzichtige buitenrand, donker label met tekstregels, gedraaid."""
    px = dpi / 25.4
    size = int(140 * px)
    img = np.full((size, size, 3), 238, np.uint8)
    c = (size // 2 + 7, size // 2 - 5)
    cv2.circle(img, c, int(60 * px), (205, 205, 205), -1, cv2.LINE_AA)
    cv2.circle(img, c, int(58.5 * px), (30, 30, 30), -1, cv2.LINE_AA)
    cv2.circle(img, c, int(7.5 * px), (238, 238, 238), -1, cv2.LINE_AA)
    lab = np.zeros_like(img)
    for i, t in enumerate(["Lighthouse Recordings", "Typography quality", "Made in Holland",
                           "All rights reserved"]):
        cv2.putText(lab, t, (c[0] - int(40 * px), c[1] + int((16 + 7 * i) * px)), cv2.FONT_HERSHEY_SIMPLEX,
                    0.06 * px, (255, 255, 255), max(1, int(0.2 * px)), cv2.LINE_AA)
    cv2.putText(lab, "Havenlicht", (c[0] - int(30 * px), c[1] - int(25 * px)), cv2.FONT_HERSHEY_SIMPLEX,
                0.15 * px, (255, 255, 255), max(2, int(0.5 * px)), cv2.LINE_AA)
    M = cv2.getRotationMatrix2D(c, angle, 1.0)
    lab = cv2.warpAffine(lab, M, (size, size))
    inside = np.zeros((size, size), np.uint8)
    cv2.circle(inside, c, int(56 * px), 1, -1)
    img[(lab[..., 0] > 128) & (inside > 0)] = (235, 235, 235)
    Image.fromarray(img).save(path, dpi=(dpi, dpi))
    return c, 60 * px


def test_disc_cut_round_and_upright(tmp_path):
    src = tmp_path / "disc.tif"
    (cx, cy), r = make_disc(src, 37.0)
    img, dpi, _ = imaging.load(src)
    fx, fy, fr = imaging.find_disc(img, dpi)
    assert abs(fx - cx) < 2 and abs(fy - cy) < 2 and abs(fr - r) < 2
    res = imaging.process(src, tmp_path / "a.tif", border_px=30, shape="circle", expected_mm=(120, 120))
    assert abs(res.angle + 37.0) < 1.5  # 37° terug: de tekst staat weer horizontaal en rechtop
    assert abs(res.size_mm[0] - 120) < 1.0
    out = np.asarray(Image.open(tmp_path / "a.tif").convert("RGB"))
    assert out.shape[0] == out.shape[1]
    assert out[0, 0].min() == 255 and out[25, out.shape[1] // 2].min() == 255  # rand en buiten de disc wit
    assert out[36, out.shape[1] // 2].max() < 230  # direct daarna begint de disc
    h = out.shape[0] // 2
    assert out[h, h].min() > 250  # middengat wit
    names = [a[0] for a in res.actions]
    assert names[:3] == ["Rechtgezet", "Rondom uitgesneden", "Middengat"]


# ---------------------------------------------------------------- cd-single

def make_foldout(path, dpi=300, quarter=1, folds=True):
    """Uitklapvel (flap | rug | voorkant | achterkant) op een A4-glasplaat, een kwartslag gedraaid."""
    px = dpi / 25.4
    mm = lambda v: int(round(v * px))
    art = np.full((mm(121), mm(281), 3), (40, 40, 60), np.uint8)
    art[:, mm(18.6):mm(155.8)] = (150, 40, 40)  # voorkant rood
    art[:, mm(155.8):] = (40, 110, 50)  # achterkant groen
    cv2.rectangle(art, (mm(24), mm(6)), (mm(150), mm(114)), (190, 170, 60), -1)  # randen van vlakken zijn geen vouw
    if folds:
        for x in (18.6, 155.8):
            art[:, mm(x) - 2:mm(x) + 2] = 215
    bed = np.full((mm(297), mm(216), 3), 238, np.uint8)
    a = np.rot90(art, quarter)
    bed[mm(8):mm(8) + a.shape[0], mm(40):mm(40) + a.shape[1]] = a
    Image.fromarray(bed).save(path, dpi=(dpi, dpi))


@pytest.mark.parametrize("lying", [1, 3])
def test_single_upright_and_front_only_cover(tmp_path, lying):
    from cdartwork import pipeline
    from cdartwork.config import Settings
    s = Settings()
    prj = Project.create(tmp_path, Release(artist="A", title="T", packaging="single"), checklist("single"))
    p = prj.parts[0]
    make_foldout(prj.original(p), quarter=lying)
    pipeline.process_part(prj, p, s)
    st = prj.state(p)
    assert st.quarter == 4 - lying and not [w for w in st.warnings if "dpi" not in w]
    pipeline.rebuild_outputs(prj, s)
    cover = np.asarray(Image.open(prj.folder / "3 FLAC-tags" / "cover.jpg")).astype(int)
    assert abs(cover.shape[1] / cover.shape[0] - 135.7 / 115.8) < 0.03
    for col in (cover[:, 4], cover[:, -5]):  # links en rechts nog net de voorkant, geen rug, vouw of achterkant
        assert np.abs(col.mean(axis=0) - [150, 40, 40]).max() < 25
    sheet = Image.open(prj.folder / "4 Discogs" / "01 Hoes buitenkant.jpg")
    assert sheet.width > 2.2 * sheet.height  # het hele vel, liggend
    prj.save()
    assert Project.load(prj.folder).state(p).front == st.front


def test_single_without_visible_folds_warns(tmp_path):
    src = tmp_path / "o.tif"
    make_foldout(src, folds=False)
    kw = dict(expected_mm=(281, 121), warn_size_mm=10, find_cover=True)
    res = imaging.process(src, tmp_path / "a.tif", **kw)
    assert res.quarter == 3 and res.front and any("Vouwen" in w for w in res.warnings)
    res = imaging.process(src, tmp_path / "a.tif", override={"quarter": 1}, **kw)
    assert res.quarter == 1  # D gaat voor


# ---------------------------------------------------------------- Discogs-collectie

def disc_info(rid, artist, title, fmt="CD", **kw):
    return {"id": rid, "title": title, "year": 1993, "artists": [{"name": artist, "join": ""}],
            "labels": [{"name": "Island Records (2)", "catno": "CID 573"}],
            "formats": [{"name": fmt, "descriptions": ["Single"]}], **kw}


class FakeDiscogs:
    """Vervangt urlopen: twee pagina's collectie, met een lp, een dubbel exemplaar en één keer een 429."""

    def __init__(self):
        self.urls, self.busy = [], True

    def __call__(self, req, timeout=0):
        import io
        import urllib.error
        from urllib.parse import parse_qs, urlparse
        assert req.get_header("Authorization") == "Discogs token=geheim"
        u = urlparse(req.full_url)
        self.urls.append(req.full_url)
        if u.path == "/oauth/identity":
            d = {"username": "bas t"}
        elif u.path == "/users/bas%20t/collection/folders":
            d = {"folders": [{"id": 1, "name": "Uncategorized", "count": 1}, {"id": 7, "name": "Cd's", "count": 4},
                             {"id": 0, "name": "All", "count": 5}]}
        elif u.path == "/users/bas%20t/collection/folders/7/releases":
            page = int(parse_qs(u.query)["page"][0])
            if page == 2 and self.busy:
                self.busy = False
                raise urllib.error.HTTPError(req.full_url, 429, "", {}, None)
            rows = {1: [disc_info(11, "Björk (3)", "Play Dead"), disc_info(12, "Iemand", "Een lp", "Vinyl")],
                    2: [disc_info(11, "Björk (3)", "Play Dead"), disc_info(13, "Crowded House", "Weather With You")]}
            d = {"pagination": {"pages": 2}, "releases": [{"basic_information": r} for r in rows[page]]}
        else:
            raise urllib.error.HTTPError(req.full_url, 404, "", {}, None)
        return io.BytesIO(json.dumps(d).encode())


def test_discogs_collection(tmp_path, monkeypatch):
    from cdartwork import discogs_api as da
    from cdartwork.config import Settings
    monkeypatch.setenv("APPDATA", str(tmp_path))
    c = da.Client("geheim", FakeDiscogs(), wait=0)
    user = c.identity()
    assert [f["name"] for f in c.folders(user)] == ["Hele collectie", "Cd's", "Uncategorized"]
    coll = c.collection(user, 7)
    assert [i.id for i in coll.items] == [11, 13] and coll.skipped == 1
    assert [i.id for i in coll.search("bjork cid 573")] == [11] and coll.search("vinyl") == []
    rel = coll.items[0].release("single")
    assert (rel.artist, rel.year, rel.label, rel.catno, rel.discogs_id) == ("Björk", "1993", "Island Records", "CID 573", "11")
    da.save_cache(coll)
    s = Settings(discogs_token="geheim", discogs_user=user, discogs_folder=7)
    assert da.load_cache(s) == coll
    s.discogs_folder = 1  # andere map: de oude lijst geldt niet
    assert da.load_cache(s).items == []
    with pytest.raises(da.DiscogsError):
        c.collection(user, 99)


def test_discogs_artist_names():
    from cdartwork.discogs_api import parse_item
    i = parse_item({"id": 5, "title": "X", "year": 0, "labels": [{"name": "L", "catno": "none"}],
                    "artists": [{"name": "A (2)", "join": "&"}, {"name": "B", "anv": "Bee", "join": ","},
                                {"name": "C", "join": ""}],
                    "formats": [{"name": "Box Set"}, {"name": "CD", "text": "Digipak"}]})
    assert (i.artist, i.year, i.catno, i.format) == ("A & Bee, C", "", "", "Box Set, CD, Digipak")


def test_guess_packaging():
    from cdartwork.discogs_api import guess_packaging
    assert guess_packaging("CD, Single, Reissue, Cardsleeve")[0] == "sleeve"
    assert guess_packaging("CD, Album, Digipak")[0] == "digipak"
    assert guess_packaging("CD, Single, Slimline")[0] == "slim"
    assert guess_packaging("CD, Single")[0] == "single"
    assert guess_packaging("CD, Maxi-Single")[0] == "single"
    assert guess_packaging("CD, Compilation, Remastered")[0] == "jewel"
    assert guess_packaging("CD, Album, Reissue")[0] == "jewel"
    key, why = guess_packaging("CD, Single, Reissue, Cardsleeve")
    assert "Cardsleeve" in why


def test_white_paper_on_white_lid_keeps_text():
    """Wit papier op een witte klep: tekst en logo midden op het papier mogen nooit wit worden."""
    from cdartwork import imaging as I
    lid = (232, 235, 234)
    img = np.full((1600, 1400, 3), lid, np.uint8)
    cv2.rectangle(img, (200, 200), (1200, 1400), (238, 238, 236), -1)  # papier, bijna zo licht als de klep
    cv2.rectangle(img, (260, 260), (1140, 700), (40, 90, 200), -1)    # afbeelding
    cv2.rectangle(img, (200, 200), (1200, 230), (20, 20, 20), -1)     # zwarte rand alleen boven
    cv2.putText(img, "CREDITS", (500, 1100), cv2.FONT_HERSHEY_SIMPLEX, 2.5, (30, 30, 30), 6)
    det = I.detect(img, 600)
    out, _ = I.straighten_and_crop(img, det, dpi=600)
    gray = cv2.cvtColor(out, cv2.COLOR_RGB2GRAY)
    assert (gray < 100).sum() > 8000  # rand + tekst staan er nog
    h, w = gray.shape
    mid = gray[int(h * 0.55):int(h * 0.75), int(w * 0.2):int(w * 0.8)]
    assert (mid < 100).sum() > 3000, "tekst midden op het papier is weggehaald"
