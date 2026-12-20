"""Deel 3: de gecorrigeerde tekst van inlay-achterkant en ruggen, en de Discogs-velden die daaruit te lezen zijn.

Niets komt van Discogs: elke waarde staat letterlijk op de inlay (of in de releasegegevens die de gebruiker invulde)
en wordt alleen bij het Discogs-veld gezet waar hij hoort. Velden die varianten van elkaar onderscheiden, zijn
gemarkeerd als zoeksleutel voor de volgende fase (de juiste release op Discogs vinden).
"""
from __future__ import annotations

import json
import re
import shutil
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from cdartwork.export import read_ocr
from cdartwork.project import REPLACED, TEXT, Project, safe_name
from cdartwork.textnorm import normalize

SOURCE_KINDS = ("inlay_back", "spine")
SPINE_EDGE = 0.10  # deel van de breedte aan weerszijden waar op een inlay-achterkant de ruggen zitten

GROUPS = ["Release", "Tracklist", "Credits", "Companies", "Barcode and Other Identifiers", "Notes"]

# (groep, Discogs-naam, zoeksleutel)
FIELDS: list[tuple[str, str, bool]] = [
    ("Release", "Artist", True), ("Release", "Title", True), ("Release", "Label", True),
    ("Release", "Catalog#", True), ("Release", "Format", False), ("Release", "Country", False),
    ("Release", "Released", False), ("Release", "Genre", False),
    ("Credits", "Producer", False), ("Credits", "Recorded By", False), ("Credits", "Mixed By", False),
    ("Credits", "Mastered By", False), ("Credits", "Engineer", False), ("Credits", "Arranged By", False),
    ("Credits", "Written-By", False), ("Credits", "Photography By", False), ("Credits", "Design", False),
    ("Credits", "Liner Notes", False),
    ("Companies", "Phonographic Copyright (p)", False), ("Companies", "Copyright (c)", False),
    ("Companies", "Recorded At", False), ("Companies", "Mixed At", False), ("Companies", "Mastered At", False),
    ("Companies", "Licensed From", False), ("Companies", "Marketed By", False),
    ("Companies", "Distributed By", True), ("Companies", "Manufactured By", False),
    ("Barcode and Other Identifiers", "Barcode", True), ("Barcode and Other Identifiers", "Label Code", True),
    ("Barcode and Other Identifiers", "Rights Society", False), ("Barcode and Other Identifiers", "SPARS Code", False),
    ("Barcode and Other Identifiers", "Price Code", True), ("Barcode and Other Identifiers", "Matrix / Runout", True),
    ("Notes", "Notes", False),
]
EMPTY_HINT = {
    "Genre": "staat zelden op een inlay",
    "Matrix / Runout": "staat op de cd zelf: zelf intypen",
    "Manufactured By": "staat vaak op de cd zelf",
    "Notes": "zelf invullen als iets het vermelden waard is",
}


@dataclass
class Line:
    text: str
    part: str  # id van het onderdeel
    bbox: list[float]  # fracties van het archiefbeeld
    section: str  # "Achterkant", "Rug links", "Rug rechts", "Rug"


@dataclass
class Field:
    group: str
    name: str
    value: str = ""
    how: str = ""
    key: bool = False
    part: str = ""
    bbox: list[float] = field(default_factory=list)
    edited: bool = False

    @property
    def id(self) -> str:
        return f"{self.group}|{self.name}"


@dataclass
class Track:
    position: str
    title: str
    duration: str = ""
    part: str = ""
    bbox: list[float] = field(default_factory=list)


# ---------------------------------------------------------------- bronnen

def sources(prj: Project) -> list:
    return [p for p in prj.parts if p.kind in SOURCE_KINDS and prj.state(p).status in ("ok", "check")]


def source_lines(prj: Project, approved_only: bool = False) -> list[Line]:
    """Regels in leesvolgorde, met de gecorrigeerde tekst uit tabblad 2."""
    out: list[Line] = []
    for p in sources(prj):
        st = prj.state(p)
        if approved_only and st.ocr_status != "approved":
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
            if p.kind == "spine":
                sec = "Rug"
            else:
                cx = (b[0] + b[2]) / 2
                sec = "Rug links" if ln.get("vertical") and cx < SPINE_EDGE else (
                    "Rug rechts" if ln.get("vertical") and cx > 1 - SPINE_EDGE else "Achterkant")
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
    return [f"CD Artwork · {kind}", f"Release : {rel} {extra}".rstrip(), f"Bron    : {source}",
            f"Gemaakt : {datetime.now():%d-%m-%Y %H:%M}"]


def inlay_ready(prj: Project) -> bool:
    src = sources(prj)
    return bool(src) and all(prj.state(p).ocr_status == "approved" for p in src)


def build_inlay_text(prj: Project) -> str:
    src = sources(prj)
    names = ", ".join(f"{prj.state(p).base}.tif" for p in src)
    out = _head(prj, "inlay-tekst", names or "-")
    out.append("Gelezen : PaddleOCR, gecorrigeerd en goedgekeurd in tabblad 2")
    lines = source_lines(prj, approved_only=True)
    order = ["Rug links", "Rug rechts", "Rug", "Achterkant"]
    for p in src:
        for sec in order:
            part_lines = [ln.text for ln in lines if ln.part == p.id and ln.section == sec]
            if part_lines:
                label = sec if p.kind == "inlay_back" else f"Rug ({prj.state(p).base})"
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
COUNTRIES = {
    "holland": "Netherlands", "the netherlands": "Netherlands", "netherlands": "Netherlands", "nederland": "Netherlands",
    "germany": "Germany", "w. germany": "Germany", "west germany": "Germany", "deutschland": "Germany",
    "eu": "Europe", "e.u.": "Europe", "the eu": "Europe", "europe": "Europe",
    "uk": "UK", "u.k.": "UK", "england": "UK", "great britain": "UK", "britain": "UK",
    "usa": "US", "u.s.a.": "US", "us": "US", "u.s.": "US", "the usa": "US",
    "france": "France", "belgium": "Belgium", "belgie": "Belgium", "belgië": "Belgium", "austria": "Austria",
    "japan": "Japan", "canada": "Canada", "italy": "Italy", "spain": "Spain", "sweden": "Sweden",
    "denmark": "Denmark", "norway": "Norway", "australia": "Australia", "switzerland": "Switzerland",
    "taiwan": "Taiwan", "korea": "South Korea", "mexico": "Mexico", "brazil": "Brazil", "argentina": "Argentina",
}

# rol -> lijst van patronen; een patroon met 'loc' vangt ook de plaats (in/at/bij ...)
CREDIT_PATTERNS: list[tuple[list[str], list[str]]] = [
    (["Recorded By", "Mixed By"], [r"(?:recorded and mixed|opgenomen en gemixt|opgenomen en gemengd|aufgenommen und gemischt) (?:by|door|von)"]),
    (["Producer"], [r"produced by", r"producer\s*:", r"geproduceerd door", r"productie\s*:", r"produziert von", r"produktion\s*:"]),
    (["Recorded By"], [r"recorded by", r"opgenomen door", r"aufgenommen von", r"recording\s*:", r"opname\s*:"]),
    (["Mixed By"], [r"mixed by", r"gemixt door", r"gemengd door", r"abgemischt von", r"gemischt von", r"mix\s*:"]),
    (["Mastered By"], [r"mastered by", r"gemasterd door", r"mastering\s*:", r"gemastert von"]),
    (["Engineer"], [r"engineered by", r"engineer\s*:", r"technicus\s*:", r"techniek\s*:", r"toningenieur\s*:"]),
    (["Arranged By"], [r"arranged by", r"arrangementen?\s*:", r"gearrangeerd door", r"arrangiert von"]),
    (["Written-By"], [r"all (?:songs|tracks|titles) (?:written )?by", r"all (?:songs|tracks|titles)\s*:", r"written by",
                      r"alle nummers\s*(?:geschreven )?(?:door|:)", r"words and music(?: by|:)", r"tekst en muziek\s*:",
                      r"musik und text\s*:"]),
    (["Photography By"], [r"photography(?: by|\s*:)", r"photos?(?: by|\s*:)", r"foto'?s?\s*:", r"fotografie\s*:",
                          r"fotos? von"]),
    (["Design"], [r"(?:cover |sleeve |art )?design(?: by|\s*:)", r"ontwerp\s*:", r"vormgeving\s*:", r"artwork(?: by|\s*:)",
                  r"gestaltung\s*:"]),
    (["Liner Notes"], [r"liner notes(?: by|\s*:)", r"hoestekst\s*:"]),
]
AT_OF = {"Recorded By": "Recorded At", "Mixed By": "Mixed At", "Mastered By": "Mastered At"}
COMPANY_PATTERNS: list[tuple[str, list[str]]] = [
    ("Distributed By", [r"distributed by", r"distribution\s*:", r"distributie\s*:", r"gedistribueerd door",
                        r"vertrieb\s*:", r"vertrieb durch", r"distribu[ée] par"]),
    ("Manufactured By", [r"manufactured by", r"made by", r"hergestellt von", r"geproduceerd en gedistribueerd door",
                         r"fabriqu[ée] par"]),
    ("Marketed By", [r"marketed by", r"marketing\s*:"]),
    ("Licensed From", [r"(?:under )?licen[cs]ed? from", r"in licentie van", r"unter lizenz von"]),
]


def _clean(v: str) -> str:
    v = re.sub(r"\s+", " ", v).strip(" ,;:-–")
    return v


def _ean_ok(digits: str) -> bool:
    if len(digits) not in (8, 12, 13) or not digits.isdigit():
        return False
    d = [int(c) for c in digits.zfill(13)]
    s = sum(x * (3 if i % 2 else 1) for i, x in enumerate(d[:12]))
    return (10 - s % 10) % 10 == d[12]


def _split_names(v: str) -> list[str]:
    parts = re.split(r"\s*(?:,|&| and | en | und )\s*", v)
    return [p for p in (_clean(x) for x in parts) if p]


def extract(prj: Project, lines: list[Line] | None = None) -> tuple[list[Field], list[Track]]:
    """Herkent de Discogs-velden in de regels van inlay en ruggen."""
    if lines is None:
        lines = source_lines(prj)
    found: dict[str, Field] = {}
    tracks: list[Track] = []

    def put(name: str, value: str, how: str, ln: Line | None = None, append: bool = False):
        value = _clean(value)
        if not value:
            return
        grp = next(g for g, n, _ in FIELDS if n == name)
        f = found.get(name)
        if f and append and value.lower() not in [x.lower() for x in _split_names(f.value)]:
            f.value = f"{f.value}, {value}"
            return
        if f:
            return
        key = next(k for _, n, k in FIELDS if n == name)
        found[name] = Field(grp, name, value, how, key, ln.part if ln else "", list(ln.bbox) if ln else [])

    r = prj.release
    spine_text = " ".join(ln.text.lower() for ln in lines if ln.section.startswith("Rug"))
    for name, val in (("Artist", r.artist), ("Title", r.title), ("Label", r.label), ("Catalog#", r.catno)):
        if val:
            on_spine = val.lower() in spine_text
            src = next((ln for ln in lines if val.lower() in ln.text.lower()), None)
            put(name, val, "staat op de rug" if on_spine else ("staat op de inlay" if src else "releasegegevens"), src)
    put("Format", "CD", "soort release")
    if r.ean and _ean_ok(r.ean):
        put("Barcode", r.ean, "streepjescode, controlecijfer klopt")

    # tracklist per regel: "1 Titel 3:42", "01. Titel (3:42)", "1) Titel 3.42"
    rest: list[Line] = []
    for ln in lines:
        m = re.match(r"^\s*(\d{1,2})[.)]?\s+(.+?)\s*\(?(\d{1,2})[:.](\d{2})\)?\s*$", ln.text)
        if m and 0 < int(m.group(1)) < 100:
            tracks.append(Track(str(int(m.group(1))), _clean(m.group(2)), f"{int(m.group(3))}:{m.group(4)}",
                                ln.part, list(ln.bbox)))
        else:
            rest.append(ln)

    # de rest als doorlopende tekst per onderdeel en vlak, zodat zinnen over meer regels heen gevonden worden
    paras: list[tuple[str, list[tuple[int, Line]]]] = []
    for ln in rest:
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

        # ℗ en ©, met jaar en bedrijf: "℗ & © 1998 Kadegeluid", "(P) 1998 X", "© 1998 X"
        for m in re.finditer(r"(℗|\(p\)|©|\(c\))(?:\s*(?:&|and|en|/|\+)\s*(℗|\(p\)|©|\(c\)))?\s*(\d{4})\s*,?\s*([^.;]+)", t, re.I):
            marks = {(m.group(1) or "").lower(), (m.group(2) or "").lower()}
            company = _clean(re.split(r"\b(?:distribut|made in|printed in|all rights|alle rechten|lc\s*\d)",
                                      m.group(4), flags=re.I)[0])
            ln = at(m.start())
            if marks & {"℗", "(p)"}:
                put("Phonographic Copyright (p)", company, f"℗ {m.group(3)}", ln)
                put("Released", m.group(3), "jaar bij ℗; kan afwijken van de releasedatum", ln)
            if marks & {"©", "(c)"}:
                put("Copyright (c)", company, f"© {m.group(3)}", ln)
        for m in re.finditer(r"\b(?:made|printed|manufactured|pressed) in ([A-Za-zë. ]+?)(?=[.,;]|\s*$|\s+[A-Z(℗©])", t, re.I):
            c = COUNTRIES.get(_clean(m.group(1)).lower())
            if c:
                put("Country", c, f"„{_clean(m.group(0))}”", at(m.start()))
        m = re.search(r"\bLC[\s-]*(\d{4,5})\b", t)
        if m:
            put("Label Code", f"LC {m.group(1)}", "„LC” + 4–5 cijfers", at(m.start()))
        m = re.search(r"\b(?:" + "|".join(r for r in RIGHTS if r != "IFPI") + r")\b(?:\s*/\s*[A-Z]{2,8}\b)*", t)
        if m:
            put("Rights Society", m.group(0).replace(" ", ""), "bekende afkorting", at(m.start()))
        m = re.search(r"\b(AAD|ADD|DDD)\b", t)
        if m:
            put("SPARS Code", m.group(1), "AAD / ADD / DDD", at(m.start()))
        m = re.search(r"\b(P[MDL]|MC|TB)\s?(\d{3})\b", t)
        if m:
            put("Price Code", f"{m.group(1)} {m.group(2)}", "prijscode", at(m.start()))
        if "Barcode" not in found:
            for m in re.finditer(r"(?<![\d])(\d[\d ]{6,16}\d)(?![\d])", t):
                digits = m.group(1).replace(" ", "")
                if len(digits) in (12, 13) and _ean_ok(digits):
                    put("Barcode", digits, "cijfers onder de streepjescode", at(m.start()))
                    break
        # credits, met plaats: "Opgenomen en gemixt door X in Studio Y, Amsterdam."
        for roles, pats in CREDIT_PATTERNS:
            for pat in pats:
                rx = (r"(?P<trig>" + pat + r")\s*(?P<who>[^.;:]+?)"
                      r"(?:\s+(?P<prep>in|at|bij|im|op)\s+(?P<where>[^.;]+?))?(?=\s*[.;]|\s*$)")
                for m in re.finditer(rx, t, re.I):
                    ln = at(m.start())
                    trig = _clean(m.group("trig"))
                    for role in roles:
                        for name in _split_names(m.group("who")):
                            put(role, name, f"„{trig}”", ln, append=True)
                        if m.group("where") and role in AT_OF:
                            place = m.group("where").split(",")[0]
                            put(AT_OF[role], place, f"„… {m.group('prep')} {_clean(place)}”", ln)
        for role, pats in COMPANY_PATTERNS:
            for pat in pats:
                m = re.search(r"(?P<trig>" + pat + r")\s*(?:door|by)?\s*(?P<who>[^.;:]+?)(?=\s*[.;]|\s*$|\s+(?:made|printed) in|\s+LC\b)", t, re.I)
                if m:
                    put(role, m.group("who"), f"„{_clean(m.group('trig'))}”", at(m.start()))

    fields: list[Field] = []
    for grp, name, key in FIELDS:
        f = found.get(name) or Field(grp, name, "", EMPTY_HINT.get(name, "niet gevonden"), key)
        fields.append(f)
    return fields, tracks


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


def current(prj: Project) -> tuple[list[Field], list[Track]]:
    """Herkende velden met de aanpassingen van de gebruiker eroverheen."""
    fields, tracks = extract(prj)
    ed = load_edits(prj)
    fv = ed.get("fields", {})
    for f in fields:
        if f.id in fv:
            f.value = fv[f.id]
            f.edited = True
    if "tracks" in ed:
        tracks = [Track(**t) for t in ed["tracks"]]
    return fields, tracks


def build_fields_text(prj: Project, fields: list[Field], tracks: list[Track]) -> str:
    out = _head(prj, "Discogs-velden", inlay_txt_path(prj).name)
    for grp in GROUPS:
        if grp == "Tracklist":
            rows = [f"{t.position} | {t.title} | {t.duration}".rstrip(" |") for t in tracks if t.title or t.duration]
        else:
            rows = [f"{f.name}: {f.value}" for f in fields if f.group == grp and f.value.strip()]
        if rows:
            out += ["", f"== {grp} ==", *rows]
    keys = [f.name for f in fields if f.key and f.value.strip()]
    if keys:
        out += ["", "== Zoeksleutels ==", ", ".join(keys)]
    return "\n".join(out).replace("–", "-") + "\n"


def write_fields(prj: Project, fields: list[Field], tracks: list[Track]) -> Path:
    p = _write(fields_txt_path(prj), build_fields_text(prj, fields, tracks))
    data = {"fields": {f.id: f.value for f in fields}, "tracks": [asdict(t) for t in tracks],
            "keys": {f.name: f.value for f in fields if f.key and f.value.strip()}}
    save_edits(prj, data)
    prj.add_log(f"Discogs-velden opgeslagen: {p.name}")
    prj.save()
    return p
