"""Tekst omzetten naar normale tekens."""
from __future__ import annotations

import re
import unicodedata

_MAP = {
    "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'", "\u2032": "'", "\u00b4": "'", "`": "'",
    "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u201f": '"', "\u2033": '"', "\u00ab": '"', "\u00bb": '"',
    "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-", "\u2015": "-", "\u2212": "-",
    "\u2026": "...", "\u00a0": " ", "\u2007": " ", "\u202f": " ", "\u00ad": "", "\u200b": "",
    "\u2022": "*", "\u00b7": "·",
}
_TRANS = str.maketrans(_MAP)
_HYPHEN_BREAK = re.compile(r"(\w)-\n([a-zà-ÿ])")


def normalize(text: str) -> str:
    """NFKC (ligaturen zoals ﬁ -> fi), typografische tekens naar gewone, afbreekstreepjes samenvoegen.
    Letters met accenten en de tekens © en ℗ blijven staan."""
    t = unicodedata.normalize("NFKC", text)
    t = t.translate(_TRANS)
    t = t.replace("\r\n", "\n").replace("\r", "\n")
    t = _HYPHEN_BREAK.sub(r"\1\2", t)
    t = "\n".join(line.rstrip() for line in t.split("\n"))
    return t
