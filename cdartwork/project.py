"""Een project is één cd: een map met de vier uitvoermappen en het manifest project.json."""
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

from cdartwork.parts import PACKAGES, Part, checklist

ORIG = "1 Originelen"
ARCH = "2 Archief"
FLAC = "3 FLAC-tags"
DISCOGS = "4 Discogs"
FOLDERS = (ORIG, ARCH, FLAC, DISCOGS)
# mapnamen van eerdere versies, die bij openen worden hernoemd
OLD_FOLDERS = {"01 Origineel": ORIG, "02 Archief": ARCH, "Discogs": DISCOGS}
DELETED = "_verwijderd"
REPLACED = "_vervangen"

DONE = ("review", "ok")  # verwerkt: er is een archiefversie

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
    packaging: str = "jewel"

    @property
    def display(self) -> str:
        return f"{self.artist or 'Onbekend'} – {self.title or 'Zonder titel'}"

    @property
    def packaging_name(self) -> str:
        return PACKAGES.get(self.packaging, "Anders")

    def folder_name(self) -> str:
        s = f"{self.artist or 'Onbekend'} - {self.title or 'Zonder titel'}"
        if self.year:
            s += f" ({self.year})"
        if self.catno:
            s += f" [{self.catno}]"
        return safe_name(s)


@dataclass
class PartState:
    status: str = "todo"  # todo, scanning, processing, review, ok, error
    base: str = ""  # bestandsnaam zonder extensie, bv. "03 booklet p04-05"
    sha256: str = ""
    angle: float = 0.0
    quarter: int = 0  # kwartslagen tegen de klok in na bijsnijden
    size_px: list[int] = field(default_factory=list)
    size_mm: list[float] = field(default_factory=list)
    dpi: float = 600.0
    front: list[int] = field(default_factory=list)  # uitklapvel: voorkant [x0, y0, x1, y1] in px, binnen de witte rand
    warnings: list[str] = field(default_factory=list)
    actions: list[list[str]] = field(default_factory=list)  # [naam, toelichting] per standaardactie
    override: dict | None = None
    approved_at: str = ""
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
    """Verplaatsen met herhaalpogingen: op Windows kan een bestand kort in gebruik zijn."""
    for i in range(tries):
        try:
            shutil.move(str(src), str(dst))
            return
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(0.1)


def _state_from(d: dict) -> PartState:
    st = PartState(**{k: v for k, v in d.items() if k in PartState.__dataclass_fields__})
    if d.get("status") == "check":  # eerdere versies: verwerkt met waarschuwing
        st.status = "ok" if d.get("checked") else "review"
    if st.status in ("scanning", "processing"):
        st.status = "todo" if not st.sha256 else "review"
    return st


class Project:
    def __init__(self, folder: Path, release: Release, parts: list[Part], states: dict[str, PartState] | None = None):
        self.folder = Path(folder)
        self.release = release
        self.parts = parts
        self.states: dict[str, PartState] = states or {}
        for p in parts:
            self.states.setdefault(p.id, PartState())
        self.log: list[str] = []
        self.created = now()

    # ---------- aanmaken en laden ----------
    @classmethod
    def create(cls, root: Path, release: Release, parts: list[Part] | None = None) -> "Project":
        folder = Path(root) / release.folder_name()
        if (folder / "project.json").exists():
            return cls.load(folder)
        prj = cls(folder, release, parts if parts is not None else checklist(release.packaging))
        prj.ensure_dirs()
        prj.sync_names()
        prj.add_log(f"Project aangemaakt ({release.packaging_name}, {len(prj.parts)} onderdelen)")
        prj.save()
        return prj

    @classmethod
    def load(cls, folder: Path) -> "Project":
        folder = Path(folder)
        data = json.loads((folder / "project.json").read_text(encoding="utf-8"))
        rd = data.get("release", {})
        rel = Release(**{k: v for k, v in rd.items() if k in Release.__dataclass_fields__})
        if "packaging" not in rd:
            rel.packaging = "jewel"
        parts = [Part.from_dict(p) for p in data["parts"]]
        states = {pid: _state_from(s) for pid, s in data.get("states", {}).items()}
        prj = cls(folder, rel, parts, states)
        prj.log = data.get("log", [])
        prj.created = data.get("created", data.get("saved_at", ""))
        prj.ensure_dirs()
        return prj

    def ensure_dirs(self) -> None:
        for old, new in OLD_FOLDERS.items():
            o, n = self.folder / old, self.folder / new
            if o.is_dir() and not n.exists():
                move(o, n)
        for d in FOLDERS:
            (self.folder / d).mkdir(parents=True, exist_ok=True)

    def save(self) -> None:
        data = {
            "app": "CD-Artwork-Scanner",
            "created": self.created,
            "saved_at": now(),
            "release": asdict(self.release),
            "parts": [p.to_dict() for p in self.parts],
            "states": {pid: asdict(s) for pid, s in self.states.items() if any(p.id == pid for p in self.parts)},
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

    def index(self, part: Part) -> int:
        return self.parts.index(part)

    def part_by_id(self, pid: str) -> Part | None:
        return next((p for p in self.parts if p.id == pid), None)

    # ---------- voortgang ----------
    def counts(self) -> tuple[int, int, int]:
        """(goedgekeurd, verwerkt, totaal)"""
        ok = sum(1 for p in self.parts if self.state(p).status == "ok")
        done = sum(1 for p in self.parts if self.state(p).status in DONE)
        return ok, done, len(self.parts)

    @property
    def finished(self) -> bool:
        return bool(self.parts) and all(self.state(p).status == "ok" for p in self.parts)

    def next_todo(self, after: Part | None = None) -> Part | None:
        """Het eerstvolgende onderdeel dat nog gescand of goedgekeurd moet worden."""
        order = self.parts
        if after in order:
            i = order.index(after)
            order = order[i + 1:] + order[:i + 1]
        return next((p for p in order if self.state(p).status != "ok"), None)

    # ---------- hernummeren ----------
    def _files(self, base: str) -> list[Path]:
        return [self.folder / ORIG / f"{base}.tif", self.folder / ARCH / f"{base}.tif"]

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
        st.base = f"_hersteld {part.id}"
        for dst, rel_dir, ro in undo["moved"]:
            dst = Path(dst)
            target = self.folder / rel_dir / f"{st.base}{dst.suffix}"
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
        """Bij opnieuw scannen: vorige scan en archiefversie naar _vervangen."""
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


def find_projects(root: Path, extra: list[str] | None = None) -> list[Path]:
    """Projectmappen direct onder de archiefmap, plus eerder geopende mappen elders."""
    seen: dict[str, Path] = {}
    root = Path(root)
    if root.is_dir():
        for d in root.iterdir():
            if (d / "project.json").is_file():
                seen[str(d.resolve()).lower()] = d
    for f in extra or []:
        d = Path(f)
        if (d / "project.json").is_file():
            seen.setdefault(str(d.resolve()).lower(), d)
    return sorted(seen.values(), key=lambda d: (d / "project.json").stat().st_mtime, reverse=True)
