"""Een release-map met originelen, archief, Discogs-map, tekst en het manifest project.json."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from cdartwork.parts import Part, checklist

ORIG = "01 Origineel"
ARCH = "02 Archief"
DISCOGS = "Discogs"
TEXT = "Tekst"
OCR = "Tekst/ocr"
DELETED = "_verwijderd"
REPLACED = "_vervangen"

_BAD = '<>:"/\\|?*'


def safe_name(s: str) -> str:
    s = "".join("-" if ch in _BAD or ord(ch) < 32 else ch for ch in s)
    return " ".join(s.split()).strip(" .") or "Naamloos"


@dataclass
class Release:
    artist: str = ""
    title: str = ""
    year: str = ""
    label: str = ""
    catno: str = ""
    discogs_id: str = ""
    ean: str = ""
    tracklist: list[str] = field(default_factory=list)
    es_pressing: bool = False  # Spaanse persing: toont het Depósito Legal-veld in tabblad 2

    @property
    def display(self) -> str:
        return f"{self.artist or 'Onbekend'} – {self.title or 'Zonder titel'}"

    def folder_name(self) -> str:
        s = f"{self.artist or 'Onbekend'} - {self.title or 'Zonder titel'}"
        if self.year:
            s += f" ({self.year})"
        if self.catno:
            s += f" [{self.catno}]"
        return safe_name(s)


@dataclass
class PartState:
    status: str = "todo"  # todo, scanning, processing, ok, check, error
    base: str = ""  # bestandsnaam zonder extensie, bv. "03 booklet p04-05"
    sha256: str = ""
    angle: float = 0.0
    quarter: int = 0  # kwartslagen tegen de klok in na bijsnijden
    size_px: list[int] = field(default_factory=list)
    size_mm: list[float] = field(default_factory=list)
    dpi: float = 600.0
    warnings: list[str] = field(default_factory=list)
    checked: bool = False  # waarschuwingen gezien en akkoord bevonden
    override: dict | None = None
    ocr_status: str = "none"  # none, read
    approved_at: str = ""  # wanneer de tekst gelezen is (voor Discogs-JPEG-metadata)
    error: str = ""


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def set_readonly(path: Path, ro: bool) -> None:
    if not path.exists():
        return
    mode = path.stat().st_mode
    path.chmod((mode & ~stat.S_IWRITE) if ro else (mode | stat.S_IWRITE))


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def move(src: Path, dst: Path, tries: int = 40) -> None:
    """Verplaatsen met herhaalpogingen: op Windows kan een bestand kort in gebruik zijn (bv. bij Discogs-export)."""
    for i in range(tries):
        try:
            shutil.move(str(src), str(dst))
            return
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(0.1)


class Project:
    def __init__(self, folder: Path, release: Release, parts: list[Part], states: dict[str, PartState] | None = None):
        self.folder = Path(folder)
        self.release = release
        self.parts = parts
        self.states: dict[str, PartState] = states or {}
        for p in parts:
            self.states.setdefault(p.id, PartState())
        self.log: list[str] = []
        self.exported_at = ""

    # ---------- aanmaken en laden ----------
    @classmethod
    def create(cls, root: Path, release: Release, booklet_type: str, pages: int, inlay: bool, obi: bool) -> "Project":
        folder = Path(root) / release.folder_name()
        if (folder / "project.json").exists():
            return cls.load(folder)
        prj = cls(folder, release, checklist(booklet_type, pages, inlay, obi))
        prj.ensure_dirs()
        prj.sync_names()
        prj.add_log(f"Release aangemaakt ({booklet_type}, {pages} pagina's)")
        prj.save()
        return prj

    @classmethod
    def load(cls, folder: Path) -> "Project":
        folder = Path(folder)
        data = json.loads((folder / "project.json").read_text(encoding="utf-8"))
        rel = Release(**data["release"])
        parts = [Part.from_dict(p) for p in data["parts"]]
        states = {}
        for pid, s in data.get("states", {}).items():
            st = PartState(**{k: v for k, v in s.items() if k in PartState.__dataclass_fields__})
            if st.status in ("scanning", "processing"):
                st.status = "todo" if not st.sha256 else "ok"
            states[pid] = st
        prj = cls(folder, rel, parts, states)
        prj.log = data.get("log", [])
        prj.exported_at = data.get("exported_at", "")
        prj.ensure_dirs()
        return prj

    def ensure_dirs(self) -> None:
        for d in (ORIG, ARCH, DISCOGS, OCR):
            (self.folder / d).mkdir(parents=True, exist_ok=True)

    def save(self) -> None:
        data = {
            "app": "CD-Artwork-Scanner",
            "saved_at": now(),
            "release": asdict(self.release),
            "parts": [p.to_dict() for p in self.parts],
            "states": {pid: asdict(s) for pid, s in self.states.items() if any(p.id == pid for p in self.parts)},
            "exported_at": self.exported_at,
            "log": self.log[-500:],
        }
        tmp = self.folder / "project.json.tmp"
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.folder / "project.json")

    def add_log(self, msg: str) -> None:
        self.log.append(f"{now()}  {msg}")

    # ---------- paden ----------
    def state(self, part: Part) -> PartState:
        return self.states[part.id]

    def original(self, part: Part) -> Path:
        return self.folder / ORIG / f"{self.state(part).base}.tif"

    def archive(self, part: Part) -> Path:
        return self.folder / ARCH / f"{self.state(part).base}.tif"

    def ocr_file(self, part: Part) -> Path:
        return self.folder / OCR / f"{self.state(part).base}.json"

    def text_file(self) -> Path:
        return self.folder / TEXT / f"{safe_name(self.release.title or 'Tekst')}.txt"

    def index(self, part: Part) -> int:
        return self.parts.index(part)

    def part_by_id(self, pid: str) -> Part | None:
        return next((p for p in self.parts if p.id == pid), None)

    # ---------- hernummeren ----------
    def _files(self, base: str) -> list[Path]:
        return [self.folder / ORIG / f"{base}.tif", self.folder / ARCH / f"{base}.tif", self.folder / OCR / f"{base}.json"]

    def sync_names(self) -> None:
        """Zorgt dat bestandsnamen 01, 02, ... volgen zonder gaten (twee stappen, geen botsingen)."""
        moves: list[tuple[Path, Path]] = []
        for i, p in enumerate(self.parts):
            st = self.state(p)
            new = f"{i + 1:02d} {p.slug}"
            if st.base and st.base != new:
                for src, dst in zip(self._files(st.base), self._files(new)):
                    if src.exists():
                        moves.append((src, dst))
            st.base = new
        temps = []
        for src, dst in moves:
            tmp = src.with_name(src.name + ".renaming")
            ro = not os.access(src, os.W_OK)
            set_readonly(src, False)
            move(src, tmp)
            temps.append((tmp, dst, ro))
        for tmp, dst, ro in temps:
            move(tmp, dst)
            set_readonly(dst, ro)

    # ---------- onderdelen ----------
    def insert(self, part: Part, pos: int) -> None:
        self.parts.insert(pos, part)
        self.states[part.id] = PartState()
        self.sync_names()
        self.add_log(f"Onderdeel toegevoegd: {part.label}")
        self.save()

    def delete(self, part: Part) -> dict:
        """Verplaatst de bestanden naar _verwijderd en geeft gegevens terug om dat ongedaan te maken."""
        idx = self.index(part)
        st = self.state(part)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        trash = self.folder / DELETED / f"{stamp} {st.base}"
        moved = []
        for src in self._files(st.base):
            if src.exists():
                trash.mkdir(parents=True, exist_ok=True)
                dst = trash / f"{src.parent.name} - {src.name}"
                ro = not os.access(src, os.W_OK)
                set_readonly(src, False)
                move(src, dst)
                moved.append((str(dst), src.parent.relative_to(self.folder).as_posix(), ro))
        self.parts.remove(part)
        undo = {"part": part, "state": st, "index": idx, "moved": moved, "trash": str(trash)}
        self.sync_names()
        self.add_log(f"Onderdeel verwijderd: {part.label}" + (f" (bestanden naar {DELETED})" if moved else ""))
        self.save()
        return undo

    def undo_delete(self, undo: dict) -> Part:
        part: Part = undo["part"]
        st: PartState = undo["state"]
        self.parts.insert(min(undo["index"], len(self.parts)), part)
        self.states[part.id] = st
        # tijdelijke naam zodat sync_names de bestanden goed plaatst
        st.base = f"_hersteld {part.id}"
        for dst, rel_dir, ro in undo["moved"]:
            dst = Path(dst)
            ext = dst.suffix
            target = self.folder / rel_dir / f"{st.base}{ext}"
            move(dst, target)
            set_readonly(target, ro)
        trash = Path(undo["trash"])
        if trash.exists() and not any(trash.iterdir()):
            trash.rmdir()
        self.sync_names()
        self.add_log(f"Verwijderen ongedaan gemaakt: {part.label}")
        self.save()
        return part

    def replace_original(self, part: Part) -> None:
        """Bij opnieuw scannen: vorige scan en afgeleiden naar _vervangen."""
        st = self.state(part)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        for src in self._files(st.base):
            if src.exists():
                d = src.parent / REPLACED
                d.mkdir(exist_ok=True)
                set_readonly(src, False)
                move(src, d / f"{src.stem} {stamp}{src.suffix}")
        self.states[part.id] = PartState(base=st.base)
        self.add_log(f"Opnieuw scannen: {part.label}, vorige versie naar {REPLACED}")

    def counts(self) -> tuple[int, int, int]:
        scanned = sum(1 for p in self.parts if self.state(p).status in ("ok", "check"))
        read = sum(1 for p in self.parts if self.state(p).ocr_status == "read")
        return scanned, read, len(self.parts)
