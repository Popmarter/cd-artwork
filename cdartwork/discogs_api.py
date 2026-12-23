"""De eigen Discogs-collectie (alleen lezen), met een persoonlijk token: gebruikersnaam, mappen en de cd's in een map.

De laatst opgehaalde lijst wordt bewaard, zodat Nieuw project ook zonder internet werkt. Discogs staat 60 verzoeken
per minuut toe; bij een 429 wachten we even."""
from __future__ import annotations

import json
import os
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from cdartwork import __version__
from cdartwork.config import Settings, app_data_dir
from cdartwork.project import Release

API = "https://api.discogs.com"
TOKEN_URL = "https://www.discogs.com/settings/developers"
ALL_FOLDERS = 0  # map 0 is bij Discogs "All": de hele collectie
CD_FORMATS = ("cd", "sacd", "hybrid", "dualdisc")


class DiscogsError(RuntimeError):
    pass


@dataclass
class Item:
    """Eén cd uit de collectie."""
    id: int
    artist: str = ""
    title: str = ""
    year: str = ""
    label: str = ""
    catno: str = ""
    format: str = ""

    @property
    def details(self) -> str:
        return " · ".join(x for x in (self.year, f"{self.label} {self.catno}".strip(), self.format) if x)

    def release(self, packaging: str) -> Release:
        return Release(artist=self.artist, title=self.title, year=self.year, label=self.label, catno=self.catno,
                       discogs_id=str(self.id), packaging=packaging)


@dataclass
class Collection:
    user: str = ""
    folder: int = ALL_FOLDERS
    synced_at: str = ""
    skipped: int = 0  # andere dragers dan cd in deze map
    items: list[Item] = field(default_factory=list)

    def search(self, text: str) -> list[Item]:
        words = fold(text).split()
        if not words:
            return self.items
        return [i for i in self.items
                if all(w in fold(f"{i.artist} {i.title} {i.year} {i.label} {i.catno} {i.id}") for w in words)]

    @property
    def age_seconds(self) -> float:
        try:
            return (datetime.now() - datetime.strptime(self.synced_at, "%Y-%m-%d %H:%M:%S")).total_seconds()
        except ValueError:
            return float("inf")


def fold(s: str) -> str:
    """Kleine letters zonder accenten, zodat 'bjork' ook Björk vindt."""
    s = unicodedata.normalize("NFKD", s.lower().replace("ø", "o"))
    return "".join(ch for ch in s if not unicodedata.combining(ch))


def _clean(name: str) -> str:
    return re.sub(r" \(\d+\)$", "", name or "").strip()


def parse_item(info: dict) -> Item | None:
    """basic_information van een collectie-item; None als er geen cd bij zit."""
    formats = info.get("formats") or []
    names = [str(f.get("name", "")).lower() for f in formats]
    if names and not any(n.startswith(CD_FORMATS) for n in names):
        return None
    artist = ""
    artists = info.get("artists") or []
    for k, a in enumerate(artists):
        artist += _clean(a.get("anv") or a.get("name", ""))
        if k < len(artists) - 1:
            join = (a.get("join") or ",").strip()
            artist += ", " if join == "," else f" {join} "
    label = (info.get("labels") or [{}])[0]
    catno = label.get("catno") or ""
    fmt = []
    for f in formats:
        fmt += [f.get("name", ""), *(f.get("descriptions") or []), f.get("text") or ""]
    return Item(id=int(info["id"]), artist=artist, title=info.get("title", ""), year=str(info.get("year") or ""),
                label=_clean(label.get("name", "")), catno="" if catno.lower() == "none" else catno,
                format=", ".join(dict.fromkeys(x for x in fmt if x)))


# woorden in de formaatomschrijving van Discogs (beschrijvingen en vrije tekst) -> verpakking in de app;
# de eerste regel die past wint, dus expliciete verpakkingen gaan voor "Single"
PACKAGING_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("digipak", ("digipak", "digipack", "digi-pak", "digi pak")),
    ("sleeve", ("cardsleeve", "card sleeve", "cardboard sleeve", "cardboard", "card wallet", "digisleeve",
                "paper sleeve", "mini lp", "mini-lp", "gatefold card")),
    ("slim", ("slimline", "slim line", "slim jewel", "slim case", "slimcase")),
    ("jewel", ("jewel case", "jewelcase", "super jewel")),
    ("single", ("single", "maxi-single", "mini")),
]


def guess_packaging(fmt: str) -> tuple[str, str]:
    """(verpakking, waarom) uit de formaatomschrijving, bv. 'CD, Single, Reissue, Cardsleeve' -> sleeve.
    Noemt Discogs niets bruikbaars, dan jewel case: verreweg de meest voorkomende cd-verpakking."""
    words = [w.strip() for w in fmt.split(",") if w.strip()]
    low = [w.lower() for w in words]
    for key, terms in PACKAGING_RULES:
        for w, lw in zip(words, low):
            if any(re.search(rf"(?<![a-z]){re.escape(t)}(?![a-z])", lw) for t in terms):
                return key, f"Discogs noemt \u201c{w}\u201d"
    return "jewel", "Discogs noemt geen verpakking; jewel case is het meest gangbaar"


class Client:
    def __init__(self, token: str, opener=None, wait: float = 10.0):
        self.token = (token or "").strip()
        self.open = opener or urllib.request.urlopen
        self.wait = wait

    def get(self, path: str, **params) -> dict:
        if not self.token:
            raise DiscogsError("Vul eerst je Discogs-token in.")
        url = API + path + ("?" + urllib.parse.urlencode(params) if params else "")
        for attempt in range(4):
            req = urllib.request.Request(url, headers={
                "Authorization": f"Discogs token={self.token}", "User-Agent": f"CD-Artwork-Scanner/{__version__}"})
            try:
                with self.open(req, timeout=30) as r:
                    return json.loads(r.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                if e.code == 429 and attempt < 3:
                    time.sleep(self.wait * (attempt + 1))
                    continue
                msg = {401: "Discogs weigert het token. Kijk het na of maak een nieuw token.",
                       404: "Niet gevonden op Discogs. Bestaat de gekozen map nog?",
                       429: "Discogs heeft het even te druk. Probeer het over een minuut nog eens."}
                raise DiscogsError(msg.get(e.code, f"Discogs gaf fout {e.code}.")) from e
            except (OSError, ValueError) as e:
                raise DiscogsError("Discogs is niet bereikbaar. Controleer je internetverbinding.") from e
        raise DiscogsError("Discogs is niet bereikbaar.")

    def identity(self) -> str:
        name = self.get("/oauth/identity").get("username", "")
        if not name:
            raise DiscogsError("Discogs gaf geen gebruikersnaam terug.")
        return name

    def folders(self, user: str) -> list[dict]:
        """[{id, name, count}], met de hele collectie vooraan."""
        d = self.get(f"/users/{urllib.parse.quote(user)}/collection/folders")
        out = [{"id": int(f["id"]), "name": f.get("name", ""), "count": int(f.get("count") or 0)}
               for f in d.get("folders", [])]
        for f in out:
            if f["id"] == ALL_FOLDERS:
                f["name"] = "Hele collectie"
        return sorted(out, key=lambda f: (f["id"] != ALL_FOLDERS, f["name"].lower()))

    def collection(self, user: str, folder: int) -> Collection:
        items: dict[int, Item] = {}
        other: set[int] = set()
        page = pages = 1
        while page <= pages:
            d = self.get(f"/users/{urllib.parse.quote(user)}/collection/folders/{int(folder)}/releases",
                         per_page=100, page=page)
            pages = int((d.get("pagination") or {}).get("pages") or 1)
            for r in d.get("releases", []):
                info = r.get("basic_information") or {}
                if not info.get("id"):
                    continue
                item = parse_item(info)
                if item:
                    items[item.id] = item
                else:
                    other.add(int(info["id"]))
            page += 1
        return Collection(user=user, folder=int(folder), synced_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                          skipped=len(other), items=sorted(items.values(), key=lambda i: (fold(i.artist), fold(i.title))))


# ---------------------------------------------------------------- bewaarde lijst

def cache_path() -> Path:
    return app_data_dir() / "discogs-collectie.json"


def save_cache(c: Collection) -> None:
    tmp = cache_path().with_suffix(".tmp")
    tmp.write_text(json.dumps(asdict(c), ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, cache_path())


def load_cache(s: Settings) -> Collection:
    """De bewaarde lijst, als die bij de gekozen gebruiker en map hoort."""
    try:
        d = json.loads(cache_path().read_text(encoding="utf-8"))
        c = Collection(**{**d, "items": [Item(**i) for i in d["items"]]})
    except (OSError, ValueError, KeyError, TypeError):
        return Collection()
    return c if (c.user, c.folder) == (s.discogs_user, s.discogs_folder) else Collection()


def sync(token: str, user: str, folder: int) -> Collection:
    c = Client(token).collection(user, folder)
    save_cache(c)
    return c
