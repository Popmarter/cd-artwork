"""Verwerking van één onderdeel na het scannen, en het bijwerken van de mappen 3 FLAC-tags en 4 Discogs."""
from __future__ import annotations

from pathlib import Path

from cdartwork import imaging
from cdartwork.config import Settings
from cdartwork.parts import FOLDOUT_TOL_MM, Part
from cdartwork.project import DISCOGS, DONE, FLAC, Project, now, set_readonly, sha256


def meta_for(prj: Project, part: Part) -> dict[str, str]:
    r = prj.release
    return {
        "title": f"{r.artist} - {r.title} - {part.label}",
        "description": f"{part.label}; {r.artist} - {r.title} ({r.year}) {r.label} {r.catno}".strip(),
        "creator": "CD-Artwork-Scanner",
        "date": now(),
    }


def enhance_opts(s: Settings) -> dict:
    return {"do_descreen": s.descreen, "do_dust": s.dust, "do_color": s.color}


def process_part(prj: Project, part: Part, s: Settings, keep_approved: bool = False) -> None:
    """Origineel -> archief-TIFF met alle standaardacties. Daarna staat het onderdeel klaar voor controle,
    of blijft het goedgekeurd als dat zo was en keep_approved aan staat (opnieuw verwerken)."""
    st = prj.state(part)
    orig = prj.original(part)
    was_ok = st.status == "ok" or (keep_approved and bool(st.approved_at))
    if not st.sha256:
        st.sha256 = sha256(orig)
        set_readonly(orig, True)
    disc = part.kind == "disc"
    res = imaging.process(
        orig, prj.archive(part), border_px=s.disc_border_px if disc else s.border_px,
        background=(255, 255, 255) if disc else tuple(s.background), shape="circle" if disc else "rect",
        expected_mm=part.expected_mm, override=st.override, warn_angle=s.warn_angle,
        max_auto_angle=s.max_auto_angle, warn_size_mm=max(s.warn_size_mm, FOLDOUT_TOL_MM) if part.foldout else s.warn_size_mm, meta=meta_for(prj, part),
        enhance_opts=enhance_opts(s), default_quarter=s.default_quarter,
        find_cover=part.kind == "single_outer")
    st.angle = res.angle
    st.quarter = res.quarter
    st.size_px = list(res.size_px)
    st.size_mm = list(res.size_mm)
    st.dpi = res.dpi
    st.warnings = res.warnings
    st.actions = res.actions
    st.front = list(res.front or [])
    st.status = "ok" if (keep_approved and was_ok) else "review"
    st.error = ""
    prj.add_log(f"Verwerkt: {part.label}, hoek {res.angle:+.2f}°, {res.size_mm[0]} × {res.size_mm[1]} mm")


def approve(prj: Project, part: Part) -> None:
    st = prj.state(part)
    st.status = "ok"
    st.approved_at = now()
    prj.add_log(f"Goedgekeurd: {part.label}" + (f" ({'; '.join(st.warnings)})" if st.warnings else ""))


# ---------------------------------------------------------------- uitvoermappen

def processed(prj: Project) -> list[Part]:
    return [p for p in prj.parts if prj.state(p).status in DONE and prj.archive(p).exists()]


def _flac_plan(prj: Project, s: Settings) -> dict[str, tuple[Part, dict]]:
    """Bestandsnaam -> (onderdeel, opties). Voorkant cover.jpg, achterkant back.jpg, disc disc.jpg;
    de rest op volgorde, zoals spelers ze als 'leaflet page' tonen."""
    plan: dict[str, tuple[Part, dict]] = {}
    kw = dict(long_side=s.flac_long_side, quality=s.flac_quality, max_bytes=s.flac_max_bytes,
              trim=s.border_px, border=0)
    n = 1
    for p in processed(prj):
        name = {"front": "cover.jpg", "back": "back.jpg", "disc": "disc.jpg"}.get(p.flac_role, "")
        if not name or name in plan:
            name = imaging.discogs_name(n, p.label)
            n += 1
        opts = _disc_kw(p, s, kw)
        if name == "cover.jpg" and prj.state(p).front:  # uitklapvel: alleen de voorkant
            opts = {**opts, "box": tuple(prj.state(p).front)}
        plan[name] = (p, opts)
    return plan


def _discogs_plan(prj: Project, s: Settings) -> dict[str, tuple[Part, dict]]:
    plan: dict[str, tuple[Part, dict]] = {}
    kw = dict(long_side=s.discogs_long_side, quality=s.discogs_quality, max_bytes=s.discogs_max_bytes,
              trim=s.border_px, border=s.border_px)
    n = 1
    for p in sorted(processed(prj), key=lambda p: (p.discogs_rank, prj.parts.index(p))):
        if p.kind == "booklet_spread" and s.discogs_split and p.pages:
            a, b = p.pages.split("-")
            for side, label in (("l", f"Booklet p{a}"), ("r", f"Booklet p{b}")):
                plan[imaging.discogs_name(n, label)] = (p, {**kw, "_half": side})
                n += 1
        else:
            plan[imaging.discogs_name(n, p.label)] = (p, _disc_kw(p, s, kw))
            n += 1
    return plan


def _disc_kw(p: Part, s: Settings, kw: dict) -> dict:
    """Een rond uitgesneden disc houdt in elke JPEG zijn eigen witte rand (in px, na verkleinen)."""
    if p.kind != "disc":
        return kw
    return {**kw, "trim": s.disc_border_px, "border": s.disc_border_px}


def _write(prj: Project, s: Settings, folder: Path, plan: dict[str, tuple[Part, dict]], force: bool) -> list[dict]:
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("*.jpg"):
        if old.name not in plan:
            old.unlink()
    made = []
    for name, (p, kw) in plan.items():
        arch, out = prj.archive(p), folder / name
        kw = dict(kw)
        half = kw.pop("_half", None)
        if not force and out.exists() and out.stat().st_mtime >= arch.stat().st_mtime:
            made.append({"file": name, "part": p.id, "bytes": out.stat().st_size, "cached": True})
            continue
        if half:
            st = prj.state(p)
            w, h = (v - 2 * s.border_px for v in st.size_px)
            x = imaging.fold_x(arch, s.border_px)
            kw["box"] = (0, 0, x, h) if half == "l" else (x, 0, w, h)
        info = imaging.export_jpeg(arch, out, **kw)
        made.append({**info, "part": p.id})
    return made


def rebuild_outputs(prj: Project, s: Settings, force: bool = False) -> dict[str, list[dict]]:
    """Werkt 3 FLAC-tags en 4 Discogs bij. Bestanden die nog kloppen blijven staan, tenzij force."""
    return {
        "flac": _write(prj, s, prj.folder / FLAC, _flac_plan(prj, s), force),
        "discogs": _write(prj, s, prj.folder / DISCOGS, _discogs_plan(prj, s), force),
    }


def folder_summary(folder: Path, pattern: str = "*") -> tuple[int, int]:
    """(aantal bestanden, totaal aantal bytes) direct in een map."""
    files = [f for f in folder.glob(pattern) if f.is_file()]
    return len(files), sum(f.stat().st_size for f in files)
