"""Verwerking van één onderdeel na het scannen, en het opbouwen van de Discogs-map."""
from __future__ import annotations

from pathlib import Path

from cdartwork import imaging, ocr
from cdartwork.config import Settings
from cdartwork.parts import Part
from cdartwork.project import DISCOGS, Project, set_readonly, sha256


def meta_for(prj: Project, part: Part) -> dict[str, str]:
    r = prj.release
    return {
        "title": f"{r.artist} - {r.title} - {part.label}",
        "description": f"{part.label}; {r.artist} - {r.title} ({r.year}) {r.label} {r.catno}".strip(),
        "creator": "CD Artwork",
        "date": prj.state(part).approved_at or "",
    }


def process_part(prj: Project, part: Part, s: Settings) -> None:
    """Origineel -> archief-TIFF. Werkt de status bij (ok of check)."""
    st = prj.state(part)
    orig = prj.original(part)
    if not st.sha256:
        st.sha256 = sha256(orig)
        set_readonly(orig, True)
    res = imaging.process(
        orig, prj.archive(part), border_px=s.border_px, background=tuple(s.background),
        expected_mm=part.expected_mm, override=st.override, warn_angle=s.warn_angle,
        max_auto_angle=s.max_auto_angle, warn_size_mm=s.warn_size_mm, meta=meta_for(prj, part),
        orient=ocr.best_quarter)
    st.angle = res.angle
    st.quarter = res.quarter
    st.size_px = list(res.size_px)
    st.size_mm = list(res.size_mm)
    st.dpi = res.dpi
    st.warnings = res.warnings
    st.checked = False
    st.status = "check" if res.warnings else "ok"
    st.error = ""
    turned = {1: ", kwartslag linksom", 2: ", halve slag", 3: ", kwartslag rechtsom"}.get(res.quarter, "")
    prj.add_log(f"Verwerkt: {part.label}, hoek {res.angle:+.2f}°{turned}, {res.size_mm[0]} × {res.size_mm[1]} mm")


def detect_barcode(path: Path) -> str:
    try:
        import zxingcpp
        img, _, _ = imaging.load(path)
        for b in zxingcpp.read_barcodes(img):
            if b.format.name in ("EAN13", "UPCA", "EAN8") and b.text:
                return b.text
    except Exception:
        return ""
    return ""


def read_text(prj: Project, part: Part, s: Settings) -> dict:
    data = ocr.read(prj.archive(part), s.ocr_threshold)
    ocr.save(data, prj.ocr_file(part))
    prj.state(part).ocr_status = "review"
    prj.add_log(f"Tekst gelezen: {part.label}, {len(data['doubts'])} twijfels")
    return data


def discogs_order(prj: Project) -> list[Part]:
    done = [p for p in prj.parts if prj.state(p).status in ("ok", "check") and prj.archive(p).exists()]
    return sorted(done, key=lambda p: (p.discogs_rank, prj.parts.index(p)))


def rebuild_discogs(prj: Project, s: Settings) -> list[dict]:
    folder = prj.folder / DISCOGS
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("*.jpg"):
        old.unlink()
    made = []
    n = 1
    for p in discogs_order(prj):
        arch = prj.archive(p)
        if p.kind == "booklet_spread" and s.discogs_split_spreads and p.pages:
            st = prj.state(p)
            w, h = st.size_px
            a, b = p.pages.split("-")
            for label, box in ((f"Booklet p{a}", (0, 0, w // 2, h)), (f"Booklet p{b}", (w // 2, 0, w, h))):
                info = imaging.discogs_jpeg(arch, folder / imaging.discogs_name(n, label), long_side=s.discogs_long_side,
                                            quality=s.discogs_quality, max_bytes=s.discogs_max_bytes, box=box)
                made.append({**info, "part": p.id})
                n += 1
        else:
            info = imaging.discogs_jpeg(arch, folder / imaging.discogs_name(n, p.label), long_side=s.discogs_long_side,
                                        quality=s.discogs_quality, max_bytes=s.discogs_max_bytes)
            made.append({**info, "part": p.id})
            n += 1
    return made
