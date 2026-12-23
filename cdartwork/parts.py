"""Onderdelen van een release: welke er bij een verpakking horen, hun formaat en hoe je ze op de glasplaat legt."""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field

# kind -> (Nederlandse naam, verwacht formaat in mm of None, volgorde op Discogs, rol in FLAC-tags)
# rol: "front" wordt cover.jpg, "back" wordt back.jpg, "disc" wordt disc.jpg, "" krijgt een volgnummer
KINDS: dict[str, tuple[str, tuple[float, float] | None, int, str]] = {
    "booklet_cover": ("Booklet voorkant", (120.0, 120.0), 0, "front"),
    "digipak_front": ("Digipak voorkant", (139.0, 125.0), 0, "front"),
    "single_outer": ("Hoes buitenkant", (281.0, 121.0), 0, "front"),  # uitklapvel: flap, rug, voorkant, achterkant
    "sleeve_front": ("Hoes voorkant", (125.0, 125.0), 0, "front"),
    "inlay_back": ("Inlay achterkant", (151.0, 118.0), 1, "back"),
    "digipak_back": ("Digipak achterkant", (139.0, 125.0), 1, "back"),
    "sleeve_back": ("Hoes achterkant", (125.0, 125.0), 1, "back"),
    "booklet_spread": ("Booklet", (240.0, 120.0), 2, ""),
    "booklet_page": ("Booklet", (120.0, 120.0), 2, ""),
    "booklet_back": ("Booklet achterkant", (120.0, 120.0), 3, ""),
    "poster": ("Poster", None, 3, ""),
    "digipak_inside": ("Digipak binnenkant", (139.0, 125.0), 4, ""),
    "single_inside": ("Hoes binnenkant", (281.0, 121.0), 4, ""),
    "inlay_inside": ("Inlay binnenkant", (151.0, 118.0), 4, ""),
    "disc": ("Disc (label)", (120.0, 120.0), 5, "disc"),
    "spine": ("Rug", None, 6, ""),  # los gescande rug, bv. van een slipcase
    "obi": ("Obi", None, 7, ""),
    "sticker": ("Sticker", None, 8, ""),
    "other": ("Overig", None, 9, ""),
}

PACKAGES = {
    "jewel": "Jewel case",
    "slim": "Slimline",
    "single": "CD-single",
    "digipak": "Digipak",
    "sleeve": "Kartonnen hoes",
}

# standaard aantal bookletpagina's per verpakking (0 = geen booklet, 2 = los blad voor- en achterkant)
DEFAULT_PAGES = {"jewel": 8, "slim": 2, "single": 0, "digipak": 0, "sleeve": 0}

# het uitklapvel van een cd-single: de lengte verschilt per hoes (gemeten: 281 en 287 mm)
FOLDOUT = ("single_outer", "single_inside")
FOLDOUT_TOL_MM = 10.0


@dataclass
class Part:
    kind: str
    label: str
    pages: str = ""  # bv. "04-05"
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])

    @property
    def expected_mm(self) -> tuple[float, float] | None:
        return KINDS.get(self.kind, KINDS["other"])[1]

    @property
    def foldout(self) -> bool:
        return self.kind in FOLDOUT

    @property
    def discogs_rank(self) -> int:
        return KINDS.get(self.kind, KINDS["other"])[2]

    @property
    def flac_role(self) -> str:
        return KINDS.get(self.kind, KINDS["other"])[3]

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


def booklet(pages: int) -> list[Part]:
    """0: geen booklet; 2: los blad; 4: gevouwen; 8 of meer: geniet boekje (veelvoud van 4)."""
    if pages <= 0:
        return []
    parts = [Part("booklet_cover", "Booklet voorkant")]
    if pages >= 4:
        n = 4 if pages < 8 else pages + (-pages) % 4
        parts += [spread(a) for a in range(2, n - 1, 2)]
    parts.append(Part("booklet_back", "Booklet achterkant"))
    return parts


def checklist(packaging: str = "jewel", pages: int | None = None, disc: bool = True) -> list[Part]:
    """De onderdelen die bij een verpakking horen, in de volgorde waarin je ze scant."""
    if pages is None:
        pages = DEFAULT_PAGES.get(packaging, 0)
    parts: list[Part] = []
    if packaging == "digipak":
        parts += [Part("digipak_front", "Digipak voorkant"), Part("digipak_back", "Digipak achterkant"),
                  Part("digipak_inside", "Digipak binnenkant links"),
                  Part("digipak_inside", "Digipak binnenkant rechts")]
        parts += booklet(pages)
    elif packaging == "single":
        parts += [Part("single_outer", "Hoes buitenkant"), Part("single_inside", "Hoes binnenkant")]
        parts += booklet(pages)
    elif packaging == "sleeve":
        parts += [Part("sleeve_front", "Hoes voorkant"), Part("sleeve_back", "Hoes achterkant")]
        parts += booklet(pages)
    else:
        parts += booklet(pages)
        if packaging == "jewel":
            parts += [Part("inlay_back", "Inlay achterkant"), Part("inlay_inside", "Inlay binnenkant")]
    if disc:
        parts.append(Part("disc", "Disc (label)"))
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


def extra(kind: str, parts: list[Part]) -> Part:
    name = KINDS[kind][0]
    n = sum(1 for p in parts if p.kind == kind)
    return Part(kind, name if n == 0 else f"{name} {n + 1}")


# ---------------------------------------------------------------- op de glasplaat leggen

def placement(part: Part) -> list[str]:
    """Korte aanwijzingen om dit onderdeel op de glasplaat te leggen."""
    k = part.kind
    lines = []
    if k == "booklet_spread":
        lines.append("Sla het booklet open op deze pagina's en druk het plat; de vouw loopt van boven naar beneden.")
    elif k in ("inlay_back", "inlay_inside"):
        lines.append("Haal de inlay uit de tray en vouw de ruggen plat.")
    elif k == "disc":
        lines.append("Leg de disc met het label naar beneden op het glas. Pak hem aan de rand vast.")
    elif k == "digipak_inside":
        lines.append("Klap de digipak open en leg het paneel plat; scan elk paneel apart.")
    elif part.foldout:
        lines.append("Haal het vel uit het doosje en vouw het helemaal open, ook de smalle flap. Leg het in de lengte "
                     "op het glas; het NAPS2-profiel moet daarvoor de hele glasplaat (A4) scannen.")
        if k == "single_inside":
            lines.append("Is de binnenkant niet bedrukt? Kies dan Dit onderdeel is er niet.")
    elif k in ("booklet_cover", "booklet_back"):
        lines.append("Haal het booklet uit het doosje en sluit het.")
    if part.foldout:
        lines.append("De kant die je scant naar beneden. Boven of onder maakt niet uit: de app draait het vel zelf.")
    elif k != "disc":
        lines.append("Bedrukte kant naar beneden, met de bovenkant tegen de bovenrand van het glas.")
    lines.append("Leg het in de hoek bij de markering. Een beetje scheef is geen probleem: de app zet het recht.")
    lines.append("Klep dicht. Bij donker artwork voorkomt een vel zwart papier erachter dat er iets doorschijnt.")
    return lines
