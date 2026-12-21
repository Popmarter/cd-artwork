"""Export van alle (goedgekeurde) tekst naar één txt-bestand."""
from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path

from cdartwork.project import REPLACED, TEXT, Project
from cdartwork.textnorm import normalize

UNCHECKED = "[NIET GECONTROLEERD]"


def read_ocr(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def build_text(prj: Project) -> str:
    r = prj.release
    head = [f"{r.artist or 'Onbekend'} - {r.title or 'Zonder titel'}"]
    info = [x for x in (" ".join(v for v in (r.label, r.catno) if v), r.year, f"EAN {r.ean}" if r.ean else "") if x]
    if info:
        head.append(" · ".join(info))
    head.append(f"Bron: CD-Artwork-Scanner, geëxporteerd {datetime.now():%d-%m-%Y}")
    blocks = ["\n".join(head)]
    for p in prj.parts:
        st = prj.state(p)
        data = read_ocr(prj.ocr_file(p)) if st.base else None
        if not data:
            continue
        text = normalize(data.get("text", "")).strip("\n")
        if not text:
            continue
        title = f"== {p.label} =="
        if st.ocr_status != "approved":
            title += f" {UNCHECKED}"
        blocks.append(f"{title}\n{text}")
    return "\n\n".join(blocks).replace("–", "-") + "\n"


def all_approved(prj: Project) -> bool:
    relevant = [p for p in prj.parts if prj.state(p).status in ("ok", "check")]
    return bool(relevant) and all(prj.state(p).ocr_status == "approved" for p in relevant)


def export_txt(prj: Project) -> Path:
    out = prj.text_file()
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        d = prj.folder / TEXT / REPLACED
        d.mkdir(exist_ok=True)
        shutil.move(str(out), str(d / f"{out.stem} {datetime.now():%Y%m%d-%H%M%S}{out.suffix}"))
    data = build_text(prj).replace("\n", "\r\n").encode("utf-8")  # UTF-8 zonder BOM, Windows-regeleinden
    out.write_bytes(data)
    prj.exported_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    prj.add_log(f"Tekst geëxporteerd naar {out.name}")
    prj.save()
    return out
