"""Deel 3: de gecorrigeerde tekst van inlay, ruggen, sticker en booklet, en de Discogs-identificatievelden
die daaruit te lezen zijn.

Niets komt van Discogs: elke waarde staat letterlijk op het artwork. Dit tabblad richt zich uitsluitend op de
velden die helpen de juiste releaseversie op Discogs te identificeren: Barcode, Label Code, Rights Society,
SPARS Code, Price Code, Distribution Code en (alleen bij Spaanse persingen) Depósito Legal.
"""
from __future__ import annotations

import json
import re
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from cdartwork.export import read_ocr
from cdartwork.project import REPLACED, TEXT, Project, safe_name
from cdartwork.textnorm import normalize

# elk onderdeel dat gescand kan zijn en tekst kan dragen die voor identificatie relevant is
SOURCE_KINDS = ("inlay_back", "spine", "sticker", "inlay_inside",
                "booklet_cover", "booklet_spread", "booklet_page", "booklet_back")
SPINE_EDGE = 0.10  # deel van de breedte aan weerszijden waar op een inlay-achterkant de ruggen zitten

# Discogs-naam, zoeksleutel, alleen tonen/exporteren bij een Spaanse persing
FIELDS: list[tuple[str, bool, bool]] = [
    ("Barcode", True, False),
    ("Label Code", True, False),
    ("Rights Society", False, False),
    ("SPARS Code", False, False),
    ("Price Code", True, False),
    ("Distribution Code", True, False),
    ("Depósito Legal", False, True),
]
EMPTY_HINT = {
    "Distribution Code": "staat vaak op de inlay bij „Distributie”",
    "Depósito Legal": "alleen bij Spaanse persingen; in het kleine lettertype",
}

# Discogs-conventionele naam van het artwork-onderdeel, voor de locatietekst in de export
DISCOGS_PART_NAME = {
    "inlay_back": "the Back Inlay (Tray Card)",
    "spine": "the Spine",
    "sticker": "a sticker on the Spine",
    "inlay_inside": "an inner page of the Booklet",
    "booklet_cover": "the Booklet front cover",
    "booklet_spread": "the Booklet",
    "booklet_page": "the Booklet",
    "booklet_back": "the Booklet back cover",
}


@dataclass
class Line:
    text: str
    part: str  # id van het onderdeel
    bbox: list[float]  # fracties van het archiefbeeld
    section: str  # "Achterkant", "Rug links", "Rug rechts", "Rug"


@dataclass
class Field:
    name: str
    value: str = ""
    how: str = ""
    key: bool = False
    part: str = ""
    bbox: list[float] = field(default_factory=list)
    edited: bool = False

    @property
    def id(self) -> str:
        return self.name


# ---------------------------------------------------------------- bronnen

def sources(prj: Project) -> list:
    return [p for p in prj.parts if p.kind in SOURCE_KINDS and prj.state(p).status in ("ok", "check")]


def source_lines(prj: Project, read_only: bool = False) -> list[Line]:
    """Regels in leesvolgorde, met de tekst zoals gelezen via Lees tekst."""
    out: list[Line] = []
    for p in sources(prj):
        st = prj.state(p)
        if read_only and st.ocr_status != "read":
            continue
        data = read_ocr(prj.ocr_file(p))
        if not data:
            continue
        text = data.get("text", "")
        lines = sorted(data.get("lines", []), key=lambda ln: ln.get("start", 0))
        for ln in lines:
            t = normalize(text[ln.get("start", 0):ln.get("end", 0)]).strip()
            if not t:
                continue
            b = ln.get("bbox", [0, 0, 1, 1])
            if p.kind in ("spine", "sticker"):
                sec = "Rug"
            elif p.kind == "inlay_back":
                cx = (b[0] + b[2]) / 2
                sec = "Rug links" if ln.get("vertical") and cx < SPINE_EDGE else (
                    "Rug rechts" if ln.get("vertical") and cx > 1 - SPINE_EDGE else "Achterkant")
            else:
                sec = p.label
            out.append(Line(t, p.id, b, sec))
    return out


def file_base(prj: Project) -> str:
    return safe_name(prj.release.title or "Tekst")


def inlay_txt_path(prj: Project) -> Path:
    return prj.folder / TEXT / f"{file_base(prj)} - inlay.txt"


def fields_txt_path(prj: Project) -> Path:
    return prj.folder / TEXT / f"{file_base(prj)} - Discogs-velden.txt"


def edits_path(prj: Project) -> Path:
    return prj.folder / TEXT / "discogs-velden.json"


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        old = path.read_bytes()
        new = text.replace("\n", "\r\n").encode("utf-8")
        if old == new:
            return path
        d = path.parent / REPLACED
        d.mkdir(exist_ok=True)
        shutil.move(str(path), str(d / f"{path.stem} {datetime.now():%Y%m%d-%H%M%S}{path.suffix}"))
    path.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))  # UTF-8 zonder BOM, Windows-regeleinden
    return path


def _head(prj: Project, kind: str, source: str) -> list[str]:
    r = prj.release
    rel = f"{r.artist or 'Onbekend'} - {r.title or 'Zonder titel'}"
    extra = " ".join(x for x in (f"({r.year})" if r.year else "", f"[{r.catno}]" if r.catno else "") if x)
    return [f"CD-Artwork-Scanner · {kind}", f"Release : {rel} {extra}".rstrip(), f"Bron    : {source}",
            f"Gemaakt : {datetime.now():%d-%m-%Y %H:%M}"]


def inlay_ready(prj: Project) -> bool:
    src = sources(prj)
    return bool(src) and all(prj.state(p).ocr_status == "read" for p in src)


def build_inlay_text(prj: Project) -> str:
    src = sources(prj)
    names = ", ".join(f"{prj.state(p).base}.tif" for p in src)
    out = _head(prj, "inlay-tekst", names or "-")
    out.append("Gelezen : PaddleOCR")
    lines = source_lines(prj, read_only=True)
    for p in src:
        if p.kind == "inlay_back":
            secs = ["Rug links", "Rug rechts", "Achterkant"]
        elif p.kind in ("spine", "sticker"):
            secs = ["Rug"]
        else:
            secs = [p.label]
        for sec in secs:
            part_lines = [ln.text for ln in lines if ln.part == p.id and ln.section == sec]
            if part_lines:
                label = sec if p.kind == "inlay_back" else f"{p.label} ({prj.state(p).base})"
                out += ["", f"== {label} ==", *part_lines]
    if prj.release.ean:
        out += ["", "== Barcode (gelezen uit de streepjescode) ==", prj.release.ean]
    return "\n".join(out).replace("–", "-") + "\n"


def write_inlay_text(prj: Project) -> Path:
    p = _write(inlay_txt_path(prj), build_inlay_text(prj))
    prj.add_log(f"Inlay-tekst opgeslagen: {p.name}")
    prj.save()
    return p


# ---------------------------------------------------------------- velden herkennen

RIGHTS = ("BIEM", "STEMRA", "GEMA", "SACEM", "SDRM", "SGAE", "MCPS", "PRS", "SIAE", "SABAM", "JASRAC", "BUMA",
          "STIM", "NCB", "TEOSTO", "KODA", "AKM", "SUISA", "ASCAP", "BMI", "APRA", "AMCOS", "SOCAN", "ZAIKS", "OSA",
          "ARTISJUS", "AEPI", "SPA", "IFPI")


def _clean(v: str) -> str:
    v = re.sub(r"\s+", " ", v).strip(" ,;:-–")
    return v


def _ean_ok(digits: str) -> bool:
    if len(digits) not in (8, 12, 13) or not digits.isdigit():
        return False
    d = [int(c) for c in digits.zfill(13)]
    s = sum(x * (3 if i % 2 else 1) for i, x in enumerate(d[:12]))
    return (10 - s % 10) % 10 == d[12]


# EAN/UPC-streepjescodes worden onder de balkjes meestal gedrukt als "d dddddd dddddd"
# (1 + 6 + 6 cijfers, met een kleine markering tussen de groepen). OCR leest die markering
# soms als spatie, soms als aanhalingsteken of apostrof: beide tellen hier mee als scheiding
# tussen cijfergroepen, zolang het er niet meer dan twee op een rij zijn (dan is het geen
# streepjescode meer, maar bijvoorbeeld een los woord ertussen).
_BARCODE_NOISE = " \u00b4'\"\u2018\u2019\u201c\u201d"


def _barcode_in(t: str) -> tuple[str, int] | None:
    """Zoekt een EAN/UPC-reeks (8/12/13 cijfers, kloppend controlecijfer) in doorlopende
    tekst. Geeft de cijfers en de positie van het eerste cijfer terug, of None."""
    groups: list[list[tuple[int, str]]] = []
    cur: list[tuple[int, str]] = []
    gap = 0
    for i, ch in enumerate(t):
        if ch.isdigit():
            cur.append((i, ch))
            gap = 0
        elif ch in _BARCODE_NOISE and cur:
            gap += 1
            if gap > 2:
                groups.append(cur)
                cur, gap = [], 0
        else:
            if cur:
                groups.append(cur)
            cur, gap = [], 0
    if cur:
        groups.append(cur)
    for grp in groups:
        digits = "".join(c for _, c in grp)
        for n in (13, 12, 8):
            for start in range(len(digits) - n + 1):
                cand = digits[start:start + n]
                if _ean_ok(cand):
                    return cand, grp[start][0]
    return None


def extract(prj: Project, lines: list[Line] | None = None) -> list[Field]:
    """Herkent de Discogs-identificatievelden in de regels van inlay, ruggen, sticker en booklet."""
    if lines is None:
        lines = source_lines(prj)
    found: dict[str, Field] = {}

    def put(name: str, value: str, how: str, ln: Line | None = None):
        value = _clean(value)
        if not value or name in found:
            return
        key = next(k for n, k, _ in FIELDS if n == name)
        found[name] = Field(name, value, how, key, ln.part if ln else "", list(ln.bbox) if ln else [])

    r = prj.release
    if r.ean and _ean_ok(r.ean):
        put("Barcode", r.ean, "streepjescode, controlecijfer klopt")

    # doorlopende tekst per onderdeel en vlak, zodat patronen over meer OCR-regels heen gevonden worden
    paras: list[tuple[str, list[tuple[int, Line]]]] = []
    for ln in lines:
        if paras and paras[-1][1][-1][1].part == ln.part and paras[-1][1][-1][1].section == ln.section:
            txt, offs = paras[-1]
            offs.append((len(txt) + 1, ln))
            paras[-1] = (txt + " " + ln.text, offs)
        else:
            paras.append((ln.text, [(0, ln)]))

    for t, offs in paras:
        def at(pos: int) -> Line:
            cur = offs[0][1]
            for o, ln in offs:
                if o <= pos:
                    cur = ln
            return cur

        if "Barcode" not in found:
            hit = _barcode_in(t)
            if hit:
                digits, pos = hit
                put("Barcode", digits, "cijfers onder de streepjescode", at(pos))
        # "LC" staat vaak tussen haakjes gedrukt, los van het cijfer erachter: "(LC) 5896".
        m = re.search(r"\bLC[\s()\[\]:.,-]*(\d{4,5})\b", t)
        if m:
            put("Label Code", f"LC {m.group(1)}", "„LC” + 4–5 cijfers", at(m.start()))
        m = re.search(r"\b(?:" + "|".join(r for r in RIGHTS if r != "IFPI") + r")\b(?:\s*/\s*[A-Z]{2,8}\b)*", t)
        if m:
            put("Rights Society", m.group(0).replace(" ", ""), "bekende afkorting", at(m.start()))
        m = re.search(r"\b(AAD|ADD|DDD)\b", t)
        if m:
            put("SPARS Code", m.group(1), "AAD / ADD / DDD", at(m.start()))
        m = re.search(r"\b(P[MDLY]|MC|TB)\s?(\d{3})\b", t)
        if m:
            put("Price Code", f"{m.group(1)} {m.group(2)}", "prijscode", at(m.start()))
        m = re.search(r"distributie|distribution|distributed by", t, re.I)
        if m:
            window = t[m.end():m.end() + 60]
            m2 = re.search(r"\b([A-Z]{2,4}[\s.-]?\d{3,5})\b", window)
            if m2:
                put("Distribution Code", m2.group(1), "code bij „distributie”", at(m.start()))
        m = re.search(r"dep[oó]sito legal|d\.?\s*l\.?", t, re.I)
        if m:
            window = t[m.end():m.end() + 30]
            m2 = re.search(r"\b([A-Z]{1,2}[\s.-]?\d{3,6}[\s.-]\d{2,4})\b", window)
            if m2:
                put("Depósito Legal", m2.group(1).upper(), "„Depósito Legal” / „D.L.”", at(m.start()))

    fields: list[Field] = []
    for name, key, es_only in FIELDS:
        f = found.get(name) or Field(name, "", EMPTY_HINT.get(name, "niet gevonden"), key)
        fields.append(f)
    return fields


# ---------------------------------------------------------------- aanpassingen van de gebruiker

def load_edits(prj: Project) -> dict:
    try:
        return json.loads(edits_path(prj).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_edits(prj: Project, edits: dict) -> None:
    p = edits_path(prj)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(edits, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(p)


def current(prj: Project) -> list[Field]:
    """Herkende velden met de aanpassingen van de gebruiker eroverheen."""
    fields = extract(prj)
    ed = load_edits(prj)
    fv = ed.get("fields", {})
    for f in fields:
        if f.id in fv:
            f.value = fv[f.id]
            f.edited = True
    return fields


def _join_and(items: list[str]) -> str:
    if len(items) == 1:
        return items[0]
    return ", ".join(items[:-1]) + " and " + items[-1]


def _location_sentence(prj: Project, fields: list[Field]) -> str:
    """Eén of meer Engelse zinnen die, per artwork-onderdeel, zeggen waar de gevonden codes staan."""
    groups: dict[str, list[str]] = {}
    for f in fields:
        if not f.value.strip() or not f.part:
            continue
        part = prj.part_by_id(f.part)
        where = DISCOGS_PART_NAME.get(part.kind) if part else None
        if not where:
            continue
        label = "Depósito Legal (Spanish pressings only)" if f.name == "Depósito Legal" else f.name
        groups.setdefault(where, []).append(label)
    sentences = []
    for where, names in groups.items():
        verb = "is" if len(names) == 1 else "are"
        sentences.append(f"{_join_and(names)} {verb} printed on {where}.")
    return " ".join(sentences)


def build_fields_text(prj: Project, fields: list[Field]) -> str:
    rows = [f"{f.name}: {f.value}" for f in fields if f.value.strip()]
    out = list(rows)
    prose = _location_sentence(prj, fields)
    if prose:
        out += ["", prose]
    return "\n".join(out).replace("–", "-") + "\n"


def write_fields(prj: Project, fields: list[Field]) -> Path:
    p = _write(fields_txt_path(prj), build_fields_text(prj, fields))
    save_edits(prj, {"fields": {f.id: f.value for f in fields}})
    prj.add_log(f"Discogs-velden opgeslagen: {p.name}")
    prj.save()
    return p
