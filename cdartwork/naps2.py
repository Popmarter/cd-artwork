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
    ("Auto-rechtzetten", "Uit (CD-Artwork-Scanner zet zelf recht)"),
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


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def profile_settings(name: str) -> dict[str, str] | None:
    """De opgeslagen instellingen van een NAPS2-profiel (alleen de eenvoudige velden), of None."""
    p = profiles_xml()
    if not p.is_file():
        return None
    try:
        root = ET.parse(p).getroot()
    except ET.ParseError:
        return None
    for prof in root.iter():
        if _local(prof.tag) != "ScanProfile":
            continue
        vals = {_local(c.tag): (c.text or "").strip() for c in prof if len(c) == 0}
        if vals.get("DisplayName") == name:
            return vals
    return None


def profile_problems(name: str) -> list[str]:
    """Instellingen van het profiel die een scan niet archiefwaardig maken of de nabewerking hinderen."""
    v = profile_settings(name)
    if not v:
        return []
    out = []
    res = v.get("Resolution", "")
    m = re.search(r"(\d+)", res)
    if m and int(m.group(1)) < 600:
        out.append(f"Resolutie staat op {m.group(1)} dpi; dat moet 600 dpi zijn.")
    if v.get("BitDepth") and v["BitDepth"] != "C24Bit":
        out.append("Bitdiepte is geen 24-bit kleur.")
    if v.get("AutoDeskew", "").lower() == "true":
        out.append("Auto-rechtzetten staat aan; zet dat uit (CD-Artwork-Scanner zet zelf recht, het origineel blijft onbewerkt).")
    if v.get("MaxQuality", "").lower() == "false":
        out.append("'Maximale kwaliteit' staat uit.")
    if v.get("ExcludeBlankPages", "").lower() == "true":
        out.append("'Lege pagina's uitsluiten' staat aan.")
    return out


def gui_exe(console: str) -> Path:
    return Path(console).with_name("NAPS2.exe")


def scan_args(output: Path, profile: str, use_profile: bool = True, full_glass: bool = False) -> list[str]:
    """full_glass: de hele glasplaat (A4), voor onderdelen die langer zijn dan 260 mm; alleen zonder eigen profiel."""
    args = ["-o", str(output), "--tiffcomp", "lzw", "-f", "-v"]
    args += ["-p", profile] if use_profile else ["a4" if full_glass and a == "260x160mm" else a for a in FALLBACK_ARGS]
    return args


def command_line(console: str, args: list[str]) -> str:
    def q(a: str) -> str:
        return f'"{a}"' if re.search(r"\s", a) else a
    return " ".join([q(console)] + [q(a) for a in args])
