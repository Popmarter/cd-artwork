"""Onderdelen van een release en de checklist die volgt uit het booklet-type."""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field

# kind -> (Nederlandse naam, verwacht formaat in mm of None, volgorde op Discogs)
KINDS: dict[str, tuple[str, tuple[float, float] | None, int]] = {
    "booklet_cover": ("Booklet voorkant", (120.0, 120.0), 0),
    "inlay_back": ("Inlay achterkant", (151.0, 118.0), 1),
    "booklet_spread": ("Booklet", (240.0, 120.0), 2),
    "booklet_page": ("Booklet", (120.0, 120.0), 2),
    "booklet_back": ("Booklet achterkant", (120.0, 120.0), 3),
    "poster": ("Poster", None, 3),
    "inlay_inside": ("Inlay binnenkant", (151.0, 118.0), 4),
    "spine": ("Rug", None, 5),  # los gescande rug, bv. van een digipak of slipcase
    "obi": ("Obi", None, 6),
    "sticker": ("Sticker", None, 7),
    "other": ("Overig", None, 8),
}

BOOKLET_TYPES = {
    "none": "Geen booklet",
    "single": "Enkel blad",
    "folded4": "Gevouwen, 4 pagina's",
    "stapled": "Geniet boekje",
    "poster": "Uitvouwposter",
}


@dataclass
class Part:
    kind: str
    label: str
    pages: str = ""  # bv. "04-05"
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])

    @property
    def expected_mm(self) -> tuple[float, float] | None:
        return KINDS[self.kind][1]

    @property
    def discogs_rank(self) -> int:
        return KINDS[self.kind][2]

    @property
    def slug(self) -> str:
        """Bestandsnaamdeel zonder nummer, bv. 'booklet p04-05'."""
        s = self.label.lower().replace("p. ", "p").replace("–", "-")
        keep = "".join(ch if ch.isalnum() or ch in " -_" else " " for ch in s)
        return " ".join(keep.split())

    def to_dict(self) -> dict:
        return {"id": self.id, "kind": self.kind, "label": self.label, "pages": self.pages}

    @classmethod
    def from_dict(cls, d: dict) -> "Part":
        return cls(kind=d["kind"], label=d["label"], pages=d.get("pages", ""), id=d["id"])


def spread(a: int) -> Part:
    return Part("booklet_spread", f"Booklet p. {a:02d}–{a + 1:02d}", f"{a:02d}-{a + 1:02d}")


def checklist(booklet_type: str, pages: int = 8, inlay: bool = True, obi: bool = False) -> list[Part]:
    parts: list[Part] = []
    if booklet_type == "single":
        parts += [Part("booklet_cover", "Booklet voorkant"), Part("booklet_back", "Booklet achterkant")]
    elif booklet_type == "folded4":
        parts += [Part("booklet_cover", "Booklet voorkant"), spread(2), Part("booklet_back", "Booklet achterkant")]
    elif booklet_type == "stapled":
        n = max(8, pages + (-pages) % 4)  # geniet boekje heeft een veelvoud van 4 pagina's
        parts.append(Part("booklet_cover", "Booklet voorkant"))
        parts += [spread(a) for a in range(2, n - 1, 2)]
        parts.append(Part("booklet_back", "Booklet achterkant"))
    elif booklet_type == "poster":
        parts += [Part("poster", "Poster buitenzijde"), Part("poster", "Poster binnenzijde")]
    if inlay:
        parts += [Part("inlay_back", "Inlay achterkant"), Part("inlay_inside", "Inlay binnenkant")]
    if obi:
        parts.append(Part("obi", "Obi"))
    return parts


def next_spread(parts: list[Part]) -> tuple[Part, int]:
    """Nieuwe spread na de laatste bestaande, plus de positie waar hij hoort."""
    spreads = [i for i, p in enumerate(parts) if p.kind == "booklet_spread"]
    if spreads:
        last = parts[spreads[-1]]
        a = int(last.pages.split("-")[1]) + 1
        return spread(a), spreads[-1] + 1
    cover = next((i for i, p in enumerate(parts) if p.kind == "booklet_cover"), -1)
    return spread(2), cover + 1


_ORDER = ["booklet_cover", "booklet_spread", "booklet_page", "booklet_back", "poster",
          "inlay_back", "inlay_inside", "spine", "obi", "sticker", "other"]


def _key(p: Part) -> tuple[int, int]:
    first = int(p.pages.split("-")[0]) if p.pages[:1].isdigit() else 0
    return _ORDER.index(p.kind), first


def missing(parts: list[Part]) -> list[Part]:
    """Vaste onderdelen die (nog) niet in de lijst staan, bv. na verwijderen: ontbrekende bookletspreads
    tussen de bestaande, en voorkant, achterkant en inlay als die er niet zijn."""
    out: list[Part] = []
    have = {p.kind for p in parts}
    spreads = [p for p in parts if p.kind == "booklet_spread" and p.pages[:1].isdigit()]
    if "booklet_cover" not in have:
        out.append(Part("booklet_cover", "Booklet voorkant"))
    if spreads:
        present = {int(p.pages.split("-")[0]) for p in spreads}
        last = max(present)
        out += [spread(a) for a in range(2, last, 2) if a not in present]
    if "booklet_back" not in have:
        out.append(Part("booklet_back", "Booklet achterkant"))
    for kind in ("inlay_back", "inlay_inside"):
        if kind not in have:
            out.append(Part(kind, KINDS[kind][0]))
    return out


def position_for(part: Part, parts: list[Part]) -> int:
    """Plek in de lijst volgens de vaste volgorde (voorkant, spreads op pagina, achterkant, inlay, ...)."""
    k = _key(part)
    for i, p in enumerate(parts):
        if _key(p) > k:
            return i
    return len(parts)


def extra(kind: str, parts: list[Part]) -> Part:
    name = KINDS[kind][0]
    n = sum(1 for p in parts if p.kind == kind)
    return Part(kind, name if n == 0 else f"{name} {n + 1}")
