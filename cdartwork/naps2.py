"""Aansturing van NAPS2.Console.exe met het vaste archiefprofiel."""
from __future__ import annotations

import os
import re
import xml.etree.ElementTree as ET
from pathlib import Path

PROFILE_SETTINGS = [
    ("Profielnaam", "CDArtwork-Archief-600"),
    ("Stuurprogramma", "WIA (of TWAIN als je scanner daar beter 600 dpi ondersteunt)"),
    ("Apparaat", "Je flatbedscanner"),
    ("Papierbron", "Glasplaat (flatbed)"),
    ("Paginaformaat", "Aangepast: 260 × 160 mm, uitlijning linksboven"),
    ("Resolutie", "600 dpi"),
    ("Bitdiepte", "24-bit kleur"),
    ("Helderheid / contrast", "0 / 0"),
    ("Schaal", "1:1"),
    ("Beeldkwaliteit", "Maximale kwaliteit (verliesvrij) aangevinkt"),
    ("Auto-rechtzetten", "Uit (CD Artwork zet zelf recht)"),
    ("Lege pagina's uitsluiten", "Uit"),
]

FALLBACK_ARGS = ["--noprofile", "--driver", "wia", "--source", "glass", "--pagesize", "260x160mm",
                 "--dpi", "600", "--bitdepth", "color"]


def profiles_xml() -> Path:
    return Path(os.environ.get("APPDATA", "")) / "NAPS2" / "profiles.xml"


def list_profiles() -> list[str]:
    p = profiles_xml()
    if not p.is_file():
        return []
    try:
        root = ET.parse(p).getroot()
    except ET.ParseError:
        return []
    return [el.text or "" for el in root.iter() if el.tag.endswith("DisplayName")]


def profile_exists(name: str) -> bool:
    return name in list_profiles()


def gui_exe(console: str) -> Path:
    return Path(console).with_name("NAPS2.exe")


def scan_args(output: Path, profile: str, use_profile: bool = True) -> list[str]:
    args = ["-o", str(output), "--tiffcomp", "lzw", "-f", "-v"]
    args += ["-p", profile] if use_profile else FALLBACK_ARGS
    return args


def command_line(console: str, args: list[str]) -> str:
    def q(a: str) -> str:
        return f'"{a}"' if re.search(r"\s", a) else a
    return " ".join([q(console)] + [q(a) for a in args])
