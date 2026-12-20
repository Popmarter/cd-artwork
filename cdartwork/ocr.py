"""Tekst lezen met PaddleOCR-modellen (PP-OCRv6), lokaal uitgevoerd via RapidOCR/ONNX Runtime."""
from __future__ import annotations

import json
import re
import threading
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

from cdartwork.config import app_data_dir
from cdartwork.imaging import load
from cdartwork.textnorm import normalize

ENGINE_NAME = "PaddleOCR PP-OCRv6"
OCR_DPI = 300

_engine = None
_lock = threading.Lock()


def engine():
    global _engine
    with _lock:
        if _engine is None:
            from rapidocr import RapidOCR
            _engine = RapidOCR(params={"Global.log_level": "error"})
        return _engine


# ---------------------------------------------------------------- lezen

def _bbox(box) -> tuple[float, float, float, float]:
    pts = np.asarray(box, dtype=np.float64)
    return float(pts[:, 0].min()), float(pts[:, 1].min()), float(pts[:, 0].max()), float(pts[:, 1].max())


def _blocks(lines: list[dict]) -> list[list[int]]:
    """Groepeert regels tot blokken (aaneengesloten tekst) en zet ze in leesvolgorde."""
    n = len(lines)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    horiz = [i for i in range(n) if not lines[i]["vertical"]]
    for a in horiz:
        ax0, ay0, ax1, ay1 = lines[a]["bbox"]
        ah = ay1 - ay0
        for b in horiz:
            if b <= a:
                continue
            bx0, by0, bx1, by1 = lines[b]["bbox"]
            bh = by1 - by0
            overlap_x = min(ax1, bx1) - max(ax0, bx0)
            gap_y = max(by0 - ay1, ay0 - by1)
            if overlap_x > 0 and gap_y < 0.9 * max(ah, bh):
                parent[find(a)] = find(b)
    groups: dict[int, list[int]] = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    blocks = [sorted(g, key=lambda i: (lines[i]["bbox"][1], lines[i]["bbox"][0])) for g in groups.values()]

    def key(g):
        x0 = min(lines[i]["bbox"][0] for i in g)
        y0 = min(lines[i]["bbox"][1] for i in g)
        vertical = lines[g[0]]["vertical"]
        return (vertical, round(y0 / 80), x0)  # rugtekst achteraan; verder van boven naar beneden, links naar rechts

    return sorted(blocks, key=key)


def best_quarter(img: np.ndarray) -> int:
    """Kiest tussen een kwartslag linksom (1) en rechtsom (3) aan de hand van hoe goed de tekst leesbaar is.
    Zonder leesbare tekst: 1."""
    f = min(1.0, 1400 / max(img.shape[:2]))
    small = cv2.resize(img, (round(img.shape[1] * f), round(img.shape[0] * f)), interpolation=cv2.INTER_AREA) if f < 1 else img
    best, best_score = 1, -1.0
    for k in (1, 3):
        try:
            res = engine()(np.ascontiguousarray(np.rot90(small, k)))
            txts = list(res.txts or ())
            scores = list(res.scores or ())
        except Exception:
            continue
        score = sum(sc * len(t) for t, sc in zip(txts, scores) if sc >= 0.6)
        if score > best_score:
            best, best_score = k, score
    return best


def read(archive: Path, threshold: float = 0.85) -> dict:
    img, dpi, _ = load(archive)
    f = min(1.0, OCR_DPI / max(dpi, 1))
    if f < 1:
        img = cv2.resize(img, (round(img.shape[1] * f), round(img.shape[0] * f)), interpolation=cv2.INTER_AREA)
    H, W = img.shape[:2]
    res = engine()(img, return_word_box=True)
    raw_boxes = res.boxes if res.boxes is not None else []
    words_all = res.word_results or [()] * len(raw_boxes)
    lines = []
    for box, txt, score, words in zip(raw_boxes, res.txts or [], res.scores or [], words_all):
        x0, y0, x1, y1 = _bbox(box)
        # een cirkel of vlak in het ontwerp wordt soms als 'O' of 'I' gelezen: enorme vakken met 1-2 tekens overslaan
        if len(str(txt).strip()) <= 2 and min(x1 - x0, y1 - y0) > 0.12 * min(W, H):
            continue
        ws = []
        for w in words or ():
            wt, wsc, wb = w[0], float(w[1]), w[2]
            wt = normalize(str(wt)).strip()
            if wt:
                bx0, by0, bx1, by1 = _bbox(wb)
                ws.append({"text": wt, "score": round(wsc, 4), "bbox": [bx0 / W, by0 / H, bx1 / W, by1 / H]})
        if not ws:
            ws = [{"text": t, "score": round(float(score), 4), "bbox": [x0 / W, y0 / H, x1 / W, y1 / H]}
                  for t in normalize(str(txt)).split()]
        lines.append({
            "text": " ".join(w["text"] for w in ws),
            "score": round(float(score), 4),
            "bbox": [x0 / W, y0 / H, x1 / W, y1 / H],
            "vertical": bool((y1 - y0) > 2.0 * (x1 - x0)),
            "words": ws,
        })
    for ln in lines:  # bbox in pixels voor het groeperen
        b = ln["bbox"]
        ln["_px"] = [b[0] * W, b[1] * H, b[2] * W, b[3] * H]
    tmp = [{"bbox": ln["_px"], "vertical": ln["vertical"]} for ln in lines]
    order = _blocks(tmp)
    text_parts: list[str] = []
    doubts: list[dict] = []
    pos = 0
    for bi, block in enumerate(order):
        if bi:
            text_parts.append("\n\n")
            pos += 2
        for li_n, li in enumerate(block):
            if li_n:
                text_parts.append("\n")
                pos += 1
            ln = lines[li]
            ln["start"] = pos
            for wi, w in enumerate(ln["words"]):
                if wi:
                    text_parts.append(" ")
                    pos += 1
                if w["score"] < threshold:
                    doubts.append({"start": pos, "end": pos + len(w["text"]), "word": w["text"],
                                   "score": w["score"], "line": li, "bbox": w["bbox"], "resolved": False})
                text_parts.append(w["text"])
                pos += len(w["text"])
            ln["end"] = pos
    for ln in lines:
        ln.pop("_px", None)
    text = "".join(text_parts)
    mean = float(np.mean([w["score"] for ln in lines for w in ln["words"]])) if lines else 0.0
    return {
        "engine": ENGINE_NAME,
        "threshold": threshold,
        "image_size": [W, H],
        "mean_score": round(mean, 4),
        "lines": lines,
        "text": text,
        "doubts": doubts,
        "status": "review",
    }


def save(data: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


# ---------------------------------------------------------------- suggesties

_CONFUSIONS = [("0", "O"), ("O", "0"), ("0", "o"), ("o", "0"), ("1", "l"), ("l", "1"), ("1", "I"), ("I", "1"),
               ("l", "I"), ("I", "l"), ("l", "i"), ("i", "l"), ("rn", "m"), ("m", "rn"), ("5", "S"), ("S", "5"), ("8", "B"), ("B", "8"),
               ("c", "e"), ("e", "c"), ("vv", "w"), ("ii", "ü"), ("u", "ü"), ("e", "é"), ("a", "à"), ("rr", "r"),
               ("ll", "l"), ("cl", "d"), ("li", "h"), ("P", "℗")]
_TIME = re.compile(r"^(\d{1,2})[.,;'](\d{2})$")


def corpus_path() -> Path:
    return app_data_dir() / "woorden.json"


def load_corpus() -> Counter:
    try:
        return Counter(json.loads(corpus_path().read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return Counter()


def add_to_corpus(text: str) -> None:
    c = load_corpus()
    c.update(w for w in re.findall(r"[\wÀ-ÿ'’-]+", text) if len(w) > 1)
    corpus_path().write_text(json.dumps(dict(c.most_common(50000)), ensure_ascii=False), encoding="utf-8")


def suggestions(word: str, known: Counter | set, extra: set[str] | None = None, limit: int = 4) -> list[str]:
    out: list[str] = []
    m = _TIME.match(word)
    if m:
        out.append(f"{m.group(1)}:{m.group(2)}")
    core = word.strip(".,;:!?()[]\"'")
    lead, trail = word[: word.find(core)] if core else "", word[word.find(core) + len(core):] if core else ""
    pool = set(known) | (extra or set())
    cands = set()
    for a, b in _CONFUSIONS:
        i = core.find(a)
        while i != -1:
            cands.add(core[:i] + b + core[i + len(a):])
            i = core.find(a, i + 1)
    lowered = {p.lower(): p for p in pool}
    for c in sorted(cands, key=lambda s: -(known.get(s, 0) if isinstance(known, Counter) else 0)):
        if c in pool or c.lower() in lowered:
            s = lead + (c if c in pool else lowered[c.lower()]) + trail
            if s not in out:
                out.append(s)
    return out[:limit]
