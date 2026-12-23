"""Instellingen van de gebruiker, bewaard als JSON in %APPDATA%\\CD Artwork."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

PROFILE_NAME = "CDArtwork-Archief-600"


def app_data_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    d = Path(base) / "CD Artwork"
    d.mkdir(parents=True, exist_ok=True)
    return d


OLD_DEFAULT_ROOT = str(Path.home() / "Documents" / "CD Artwork")


def default_archive_root() -> str:
    # Niet in Documenten: daar blokkeert Windows-beveiliging (Beveiligde mappen) onbekende apps zoals NAPS2 en CD Artwork
    return str(Path.home() / "CD Artwork")


def can_write(folder: str | Path) -> bool:
    """Probeert de map te maken en er een bestand in te schrijven."""
    try:
        d = Path(folder)
        d.mkdir(parents=True, exist_ok=True)
        probe = d / ".cdartwork-schrijftest"
        probe.write_bytes(b"ok")
        probe.unlink()
        return True
    except OSError:
        return False


def find_naps2_console() -> str:
    candidates = [
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "NAPS2" / "NAPS2.Console.exe",
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "NAPS2" / "NAPS2.Console.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "NAPS2" / "NAPS2.Console.exe",
    ]
    for c in candidates:
        if c.is_file():
            return str(c)
    return str(candidates[0])


@dataclass
class Settings:
    archive_root: str = field(default_factory=default_archive_root)
    naps2_console: str = field(default_factory=find_naps2_console)
    naps2_profile: str = PROFILE_NAME
    naps2_use_profile: bool = True
    border_px: int = 3
    background: tuple[int, int, int] = (255, 255, 255)
    discogs_long_side: int = 1600
    discogs_quality: int = 88
    discogs_max_bytes: int = 4_000_000
    discogs_min_width: int = 150
    discogs_split: bool = True  # spreads als losse pagina's, elk met eigen witte rand
    disc_border_px: int = 30  # witte rand rond de rond uitgesneden disc, in alle uitvoer
    flac_long_side: int = 1400
    flac_quality: int = 90
    flac_max_bytes: int = 1_000_000
    descreen: bool = True
    dust: bool = True
    color: bool = True
    default_quarter: int = 1  # draairichting als een onderdeel dwars op de glasplaat lag; leert van D in de controle
    max_auto_angle: float = 15.0
    warn_angle: float = 5.0
    warn_size_mm: float = 3.0
    discogs_token: str = ""  # persoonlijk token; alleen gebruikt om de eigen collectie te lezen
    discogs_user: str = ""
    discogs_folder: int = 0  # 0 = hele collectie
    discogs_folder_name: str = ""
    recent: list[str] = field(default_factory=list)

    @property
    def discogs_ready(self) -> bool:
        return bool(self.discogs_token and self.discogs_user)

    @classmethod
    def path(cls) -> Path:
        return app_data_dir() / "settings.json"

    @classmethod
    def load(cls) -> "Settings":
        s = cls()
        try:
            data = json.loads(cls.path().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return s
        names = {f.name for f in fields(cls)}
        for k, v in data.items():
            if k in names:
                if k == "background":
                    v = tuple(v)
                setattr(s, k, v)
        if s.archive_root == OLD_DEFAULT_ROOT and not Path(OLD_DEFAULT_ROOT).exists():
            s.archive_root = default_archive_root()
        return s

    def save(self) -> None:
        self.path().write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")

    def add_recent(self, folder: str) -> None:
        self.recent = [folder] + [r for r in self.recent if r != folder]
        self.recent = self.recent[:10]
