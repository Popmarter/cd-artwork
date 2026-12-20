"""Releasegegevens ophalen bij Discogs (alleen lezen)."""
from __future__ import annotations

import json
import re
import urllib.request

from cdartwork import __version__
from cdartwork.project import Release


def parse_id(s: str) -> str:
    m = re.search(r"release/(\d+)", s) or re.search(r"\[r(\d+)\]", s) or re.search(r"^\s*r?(\d+)\s*$", s)
    return m.group(1) if m else ""


def fetch_release(release_id: str, token: str = "") -> Release:
    rid = parse_id(release_id)
    if not rid:
        raise ValueError("Geen geldig Discogs-releasenummer")
    req = urllib.request.Request(f"https://api.discogs.com/releases/{rid}",
                                 headers={"User-Agent": f"CDArtwork/{__version__}"})
    if token:
        req.add_header("Authorization", f"Discogs token={token}")
    with urllib.request.urlopen(req, timeout=15) as r:
        d = json.loads(r.read().decode("utf-8"))
    artist = " ".join(
        (re.sub(r" \(\d+\)$", "", a.get("anv") or a.get("name", "")) + (f" {a['join']}" if a.get("join") and a["join"] != "," else ""))
        for a in d.get("artists", [])).strip()
    labels = d.get("labels", [])
    ean = ""
    for ident in d.get("identifiers", []):
        if ident.get("type") == "Barcode":
            digits = re.sub(r"\D", "", ident.get("value", ""))
            if len(digits) in (8, 12, 13):
                ean = digits
                break
    tracks = [t.get("title", "") for t in d.get("tracklist", []) if t.get("type_") == "track"]
    return Release(
        artist=artist, title=d.get("title", ""), year=str(d.get("year") or ""),
        label=re.sub(r" \(\d+\)$", "", labels[0]["name"]) if labels else "",
        catno=labels[0].get("catno", "") if labels else "", discogs_id=rid, ean=ean, tracklist=tracks)
