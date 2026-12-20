"""Pad naar meegeleverde bestanden, ook in de gebouwde (PyInstaller) versie."""
from __future__ import annotations

import sys
from pathlib import Path


def base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent.parent


def icon_path() -> Path | None:
    for p in (base_dir() / "assets" / "cdartwork.ico", base_dir() / "assets" / "cdartwork.png"):
        if p.exists():
            return p
    return None
