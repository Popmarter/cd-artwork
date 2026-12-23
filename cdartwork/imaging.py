"""De standaardacties: rechtzetten, bijsnijden, ontrasteren, stof weg, kleur en contrast, en de JPEG-uitvoer."""
from __future__ import annotations

import io
import math
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageCms
from PIL.TiffImagePlugin import ImageFileDirectory_v2

Image.MAX_IMAGE_PIXELS = 400_000_000  # 600 dpi A4 is ruim 35 MP; dit is alleen een veiligheidsgrens

DETECT_MAX = 2400  # px, lange zijde voor detectie


@dataclass
class Detection:
    angle: float  # graden; rotatie die het artwork recht zet (cv2-conventie, tegen de klok in positief)
    center: tuple[float, float]  # volle resolutie
    size: tuple[float, float]  # breedte, hoogte in volle resolutie, na rechtzetten
    objects: int
    coverage: float  # deel van de scan dat artwork is
    background: tuple[int, int, int]
    threshold: float = 30.0
    method: str = "kleur"  # "kleur": artwork wijkt af van de achtergrond; "randen": gevonden aan de papierranden
    fill: float = 1.0  # deel van het kader dat het gevonden object vult


@dataclass
class Result:
    angle: float
    size_px: tuple[int, int]
    size_mm: tuple[float, float]
    dpi: float
    warnings: list[str] = field(default_factory=list)
    quarter: int = 0  # aantal kwartslagen tegen de klok in na het bijsnijden
    actions: list[list[str]] = field(default_factory=list)  # [naam, toelichting] per standaardactie
    front: tuple[int, int, int, int] | None = None  # voorkant op een uitklapvel, in px binnen de witte rand


class NoArtwork(Exception):
    pass


# ---------------------------------------------------------------- laden

def load(path: Path) -> tuple[np.ndarray, float, bytes | None]:
    with Image.open(path) as im:
        dpi = float(im.info.get("dpi", (600, 600))[0] or 600)
        icc = im.info.get("icc_profile")
        if im.mode != "RGB":
            im = im.convert("RGB")
        arr = np.asarray(im).copy()
    return arr, dpi, icc


# ---------------------------------------------------------------- detectie

def _background(img: np.ndarray) -> tuple[np.ndarray, float]:
    """Kleur van de achtergrond (karton of klep) en een drempel die ruis van de achtergrond overbrugt.
    Robuust tegen artwork dat de rand van de glasplaat raakt: mediaan en MAD in plaats van gemiddelde en maximum."""
    b = max(3, min(img.shape[:2]) // 100)
    strips = np.concatenate([img[:b].reshape(-1, 3), img[-b:].reshape(-1, 3),
                             img[:, :b].reshape(-1, 3), img[:, -b:].reshape(-1, 3)]).astype(np.float32)
    bg = np.median(strips, axis=0)
    d = np.linalg.norm(strips - bg, axis=1)
    med = float(np.median(d))
    mad = float(np.median(np.abs(d - med))) * 1.4826
    thr = float(np.clip(med + 6 * mad + 15, 20, 80))
    return bg, thr


def _object_mask(img: np.ndarray, bg: np.ndarray, close_px: int, thr: float) -> np.ndarray:
    """Alles wat duidelijk afwijkt van de achtergrondkleur. De drempel komt van de achtergrond zelf,
    zodat donkere delen van het artwork nooit als achtergrond tellen."""
    blur = cv2.medianBlur(img, 3).astype(np.float32)  # ruis weg zonder randen te verbreden
    dist = np.linalg.norm(blur - bg.astype(np.float32), axis=2)
    mask = (dist > thr).astype(np.uint8) * 255
    # rond element: sluit gaatjes zonder afgeronde hoeken van het artwork op te vullen
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (close_px, close_px))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5)))
    # gaten vullen: alles binnen een buitencontour hoort bij het object
    cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    filled = np.zeros_like(mask)
    cv2.drawContours(filled, cnts, -1, 255, thickness=cv2.FILLED)
    return filled


def _detect_color(small: np.ndarray, scale: float) -> tuple[Detection, np.ndarray]:
    bg, thr = _background(small)
    mask = _object_mask(small, bg, close_px=max(9, round(min(small.shape[:2]) / 60)), thr=thr)
    cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not cnts:
        raise NoArtwork("Geen artwork gevonden op de scan.")
    cnts = sorted(cnts, key=cv2.contourArea, reverse=True)
    big = cv2.contourArea(cnts[0])
    coverage = big / float(mask.shape[0] * mask.shape[1])
    if coverage < 0.002:
        raise NoArtwork("Geen artwork gevonden op de scan.")
    objects = sum(1 for c in cnts if cv2.contourArea(c) > 0.05 * big)
    (cx, cy), (rw, rh), ang = cv2.minAreaRect(cnts[0])
    # normaliseren naar (-45, 45]
    if ang > 45:
        ang -= 90
        rw, rh = rh, rw
    elif ang <= -45:
        ang += 90
        rw, rh = rh, rw
    s = 1.0 / scale
    det = Detection(angle=float(ang), center=(cx * s, cy * s), size=(rw * s, rh * s), objects=objects,
                    coverage=coverage, background=tuple(int(v) for v in bg), threshold=thr,
                    fill=float(big / max(1.0, rw * rh)))
    return det, mask


def _runs(binary: np.ndarray, length: int, vertical: bool) -> np.ndarray:
    """Houdt alleen rechte lijnstukken over van minstens `length` px (kleine onderbrekingen en 1 px scheefstand mogen)."""
    gap = max(3, length // 40)
    if vertical:
        b = cv2.dilate(binary, np.ones((1, 3), np.uint8))
        b = cv2.morphologyEx(b, cv2.MORPH_CLOSE, np.ones((gap, 1), np.uint8))
        return cv2.morphologyEx(b, cv2.MORPH_OPEN, np.ones((length, 1), np.uint8))
    b = cv2.dilate(binary, np.ones((3, 1), np.uint8))
    b = cv2.morphologyEx(b, cv2.MORPH_CLOSE, np.ones((1, gap), np.uint8))
    return cv2.morphologyEx(b, cv2.MORPH_OPEN, np.ones((1, length), np.uint8))


def _detect_edges(small: np.ndarray, scale: float, dpi: float, content: np.ndarray, bg,
                  expected_mm: tuple[float, float] | None, max_angle: float = 15.0) -> Detection | None:
    """Voor licht papier op een lichte klep: zoek de dunne schaduwlijnen van de papierranden.
    Werkt op de rechte randen rond de inhoud; een zijde zonder lijn (papier tegen de rand van de glasplaat)
    wordt aangevuld met het verwachte formaat of de beeldrand."""
    px_mm = dpi * scale / 25.4
    if px_mm < 1.5:
        return None
    gray = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY)
    k = max(3, int(round(1.2 * px_mm)) | 1)
    bh = cv2.morphologyEx(gray, cv2.MORPH_BLACKHAT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    noise = float(np.median(bh)) + 3 * float(np.median(np.abs(bh - np.median(bh)))) * 1.4826
    edges = (bh > max(3.0, noise)).astype(np.uint8) * 255

    # hoek: lengtegewogen modus van lange rechte lijnen (papierranden en tekstregels lopen evenwijdig)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 1440, threshold=int(25 * px_mm),
                            minLineLength=int(35 * px_mm), maxLineGap=int(1.5 * px_mm))
    if lines is None:
        return None
    hist: dict[float, float] = {}
    for x1, y1, x2, y2 in lines.reshape(-1, 4):
        a = math.degrees(math.atan2(y2 - y1, x2 - x1))
        a = (a + 45) % 90 - 45
        if abs(a) <= max_angle:
            key = round(a * 4) / 4
            hist[key] = hist.get(key, 0.0) + math.hypot(x2 - x1, y2 - y1)
    if not hist:
        return None
    best = max(hist, key=hist.get)
    num = den = 0.0
    for x1, y1, x2, y2 in lines.reshape(-1, 4):
        a = (math.degrees(math.atan2(y2 - y1, x2 - x1)) + 45) % 90 - 45
        if abs(a - best) <= 0.3:
            L = math.hypot(x2 - x1, y2 - y1)
            num += a * L
            den += L
    angle = num / den if den else best

    h, w = gray.shape
    c = (w / 2.0, h / 2.0)
    M = cv2.getRotationMatrix2D(c, angle, 1.0)
    rot = lambda m: cv2.warpAffine(m, M, (w, h), flags=cv2.INTER_NEAREST, borderValue=0)
    e = rot(edges)
    valid = cv2.erode(rot(np.full((h, w), 255, np.uint8)), np.ones((int(2 * px_mm) | 1,) * 2, np.uint8),
                      borderType=cv2.BORDER_CONSTANT, borderValue=0)  # randen van de glasplaat tellen niet
    e[valid == 0] = 0
    # stofjes en haren op de klep tellen niet als inhoud: alleen delen van betekenis
    n, lab, st, _ = cv2.connectedComponentsWithStats((content > 0).astype(np.uint8))
    if n > 1:
        big = st[1:, cv2.CC_STAT_AREA].max()
        keep = np.zeros(n, bool)
        keep[1:] = st[1:, cv2.CC_STAT_AREA] >= max(0.02 * big, (2 * px_mm) ** 2)
        content = keep[lab].astype(np.uint8) * 255
    cont = rot(content)
    ys, xs = np.nonzero(cont)
    if len(xs) < 20:
        return None
    cx0, cx1 = np.percentile(xs, 0.2), np.percentile(xs, 99.8)
    cy0, cy1 = np.percentile(ys, 0.2), np.percentile(ys, 99.8)
    L = int(25 * px_mm)
    vx = np.nonzero(_runs(e, L, True).any(axis=0))[0]
    hy = np.nonzero(_runs(e, L, False).any(axis=1))[0]
    tol = 1.0 * px_mm
    side = {
        "l": vx[vx <= cx0 + tol].min() if (vx <= cx0 + tol).any() else None,
        "r": vx[vx >= cx1 - tol].max() if (vx >= cx1 - tol).any() else None,
        "t": hy[hy <= cy0 + tol].min() if (hy <= cy0 + tol).any() else None,
        "b": hy[hy >= cy1 - tol].max() if (hy >= cy1 - tol).any() else None,
    }
    found = sum(v is not None for v in side.values())
    if found < 2 or (side["l"] is None and side["r"] is None) or (side["t"] is None and side["b"] is None):
        return None
    vy, vxs = np.nonzero(valid)
    lim = (vxs.min(), vxs.max(), vy.min(), vy.max())
    # verwachte maat in px, in de stand die het best past bij wat al gevonden is
    exp = None
    if expected_mm:
        ew, eh = (v * px_mm for v in expected_mm)
        fw = side["r"] - side["l"] if side["l"] is not None and side["r"] is not None else None
        fh = side["b"] - side["t"] if side["t"] is not None and side["b"] is not None else None
        if fw is None and fh is None:  # geen volledig paar: kijk naar de vorm van de inhoud
            fw, fh = cx1 - cx0, cy1 - cy0
            exp = (max(ew, eh), min(ew, eh)) if fw >= fh else (min(ew, eh), max(ew, eh))
        else:
            def err(W, H):
                return sum(abs(f - x) for f, x in ((fw, W), (fh, H)) if f is not None)
            exp = (ew, eh) if err(ew, eh) <= err(eh, ew) else (eh, ew)
    def fill(a, b, size, lo, hi):
        if a is None:
            a = max(lo, b - size) if size else lo
        if b is None:
            b = min(hi, a + size) if size else hi
        return a, b
    x0, x1 = fill(side["l"], side["r"], exp[0] if exp else None, lim[0], lim[1])
    y0, y1 = fill(side["t"], side["b"], exp[1] if exp else None, lim[2], lim[3])
    if x1 - x0 < 20 * px_mm or y1 - y0 < 20 * px_mm:
        return None
    inside = cont[int(y0):int(y1) + 1, int(x0):int(x1) + 1].astype(bool).sum()
    if inside < 0.97 * cont.astype(bool).sum():
        return None
    # middelpunt terug naar het oorspronkelijke (niet gedraaide) beeld
    Mi = cv2.invertAffineTransform(M)
    mx, my = Mi @ np.array([(x0 + x1) / 2.0, (y0 + y1) / 2.0, 1.0])
    s = 1.0 / scale
    return Detection(angle=float(angle), center=(mx * s, my * s), size=((x1 - x0 + 1) * s, (y1 - y0 + 1) * s),
                     objects=1, coverage=float((x1 - x0) * (y1 - y0) / (w * h)),
                     background=tuple(int(v) for v in bg), threshold=30.0, method="randen", fill=1.0)


def detect(img: np.ndarray, dpi: float = 600.0, expected_mm: tuple[float, float] | None = None) -> Detection:
    h, w = img.shape[:2]
    scale = min(1.0, DETECT_MAX / max(h, w))
    small = cv2.resize(img, (round(w * scale), round(h * scale)), interpolation=cv2.INTER_AREA) if scale < 1 else img
    try:
        det, mask = _detect_color(small, scale)
    except NoArtwork:
        det, mask = None, None
        bg, _ = _background(small)
    else:
        bg = det.background
    weak = det is None or det.objects > 1 or det.fill < 0.85
    if not weak and expected_mm and dpi:
        mm = sorted(v / dpi * 25.4 for v in det.size)
        exp = sorted(expected_mm)
        weak = abs(mm[0] - exp[0]) > 10 or abs(mm[1] - exp[1]) > 10
    if weak:
        content = mask if mask is not None else np.zeros(small.shape[:2], np.uint8)
        if mask is None:  # niets wijkt af van de klep: neem al het donkere (tekst) als inhoud
            g = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY)
            content = (g < np.median(g) - 40).astype(np.uint8) * 255
        alt = _detect_edges(small, scale, dpi, content, bg, expected_mm)
        if alt is not None:
            return alt
    if det is None:
        raise NoArtwork("Geen artwork gevonden op de scan.")
    return det


# ---------------------------------------------------------------- rechtzetten en bijsnijden

def _rotate_bound(img: np.ndarray, angle: float, center: tuple[float, float], fill, interp=cv2.INTER_CUBIC):
    h, w = img.shape[:2]
    M = cv2.getRotationMatrix2D(center, angle, 1.0)
    corners = np.array([[0, 0, 1], [w, 0, 1], [0, h, 1], [w, h, 1]], dtype=np.float64)
    pts = corners @ M.T
    x0, y0 = pts.min(axis=0)
    x1, y1 = pts.max(axis=0)
    M[0, 2] -= x0
    M[1, 2] -= y0
    nw, nh = int(math.ceil(x1 - x0)), int(math.ceil(y1 - y0))
    out = cv2.warpAffine(img, M, (nw, nh), flags=interp, borderMode=cv2.BORDER_CONSTANT, borderValue=fill)
    return out, M


def straighten_and_crop(img: np.ndarray, det: Detection, angle: float | None = None,
                        crop: tuple[float, float, float, float] | None = None,
                        background=(255, 255, 255)) -> tuple[np.ndarray, float]:
    """Zet recht en snijdt bij. crop = (x0, y0, x1, y1) als fracties van het rechtgezette beeld (handmatig kader)."""
    a = det.angle if angle is None else angle
    if abs(a) < 0.05:
        a = 0.0
    fill = tuple(int(v) for v in det.background)
    if a:
        rot, M = _rotate_bound(img, a, det.center, fill)
    else:
        rot, M = img, np.array([[1, 0, 0], [0, 1, 0]], dtype=np.float64)
    H, W = rot.shape[:2]
    if crop:
        x0, y0, x1, y1 = crop[0] * W, crop[1] * H, crop[2] * W, crop[3] * H
    else:
        cx, cy = M @ np.array([det.center[0], det.center[1], 1.0])
        bw, bh = det.size
        x0, y0, x1, y1 = cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2
    x0, y0 = max(0, int(round(x0))), max(0, int(round(y0)))
    x1, y1 = min(W, int(round(x1))), min(H, int(round(y1)))
    if x1 - x0 < 10 or y1 - y0 < 10:
        raise NoArtwork("Het kader is te klein.")
    out = rot[y0:y1, x0:x1].copy()
    # alles buiten de contour van het artwork wordt wit (afgeronde hoeken, randjes achtergrond)
    bg = np.array(fill, dtype=np.float32)
    if det.method == "randen" and not crop:
        return out, a  # kader ligt op de papierranden; papier en klep zijn te gelijk om op kleur te scheiden
    mask = _object_mask(out, bg, close_px=max(9, round(min(out.shape[:2]) / 40)), thr=det.threshold)
    if mask.any():
        n, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
        keep = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA])) if n > 1 else 0
        obj = (labels == keep).astype(np.uint8)
        # 1 px van de overgang naar de achtergrond weghalen (anti-aliasrandje bij afgeronde hoeken);
        # aan de beeldrand gebeurt niets, dus rechte zijden van het artwork blijven intact
        obj = cv2.erode(obj, np.ones((3, 3), np.uint8), borderType=cv2.BORDER_REPLICATE).astype(bool)
        out[~obj] = background
    return out, a


def add_border(img: np.ndarray, px: int, color=(255, 255, 255)) -> np.ndarray:
    if px <= 0:
        return img
    return cv2.copyMakeBorder(img, px, px, px, px, cv2.BORDER_CONSTANT, value=tuple(int(c) for c in color))


# ---------------------------------------------------------------- cd-single: voorkant op het uitklapvel

FOLD_FRONT_MM = 137.2  # breedte van de voorkant: van de vouw naast de rug tot de middelste vouw
FOLD_MID_MM = (145.0, 162.0)  # waar de middelste vouw ligt, vanaf de linkerkant (flap en rug) van het vel
FOLD_MID_DEFAULT_MM = 155.8
FOLD_MIN = 5.0  # zo duidelijk (grijswaarden) moet een vouwlijn minstens zijn


def _crease_profile(img: np.ndarray, dpi: float, per_mm: int = 10) -> np.ndarray:
    """Per 0,1 mm hoe duidelijk daar een doorlopende, verticale vouwlijn zit: een smal lijntje dat lichter of
    donkerder is dan beide kanten ernaast. De rand van een kleurvlak telt dus niet mee."""
    f = per_mm / (dpi / 25.4)
    small = cv2.resize(img, (max(1, round(img.shape[1] * f)), max(1, round(img.shape[0] * f))), interpolation=cv2.INTER_AREA)
    g = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY).astype(np.float32)
    h, w = g.shape
    rows = g[int(h * 0.1):int(h * 0.9)]
    soft = cv2.blur(rows, (3, 1))
    best = np.zeros(w, np.float32)
    for d in (4, 6):
        left, right = np.roll(soft, d, axis=1), np.roll(soft, -d, axis=1)
        for line in (np.minimum(rows - left, rows - right), np.minimum(left - rows, right - rows)):
            best = np.maximum(best, np.clip(line, -15, 15).mean(axis=0))
    best[:20] = best[-20:] = 0
    return best


def _peak(prof: np.ndarray, lo_mm: float, hi_mm: float, per_mm: int = 10) -> tuple[float, float]:
    """(plek in mm, sterkte) van de duidelijkste vouwlijn tussen lo en hi."""
    a, b = max(0, round(lo_mm * per_mm)), min(len(prof), round(hi_mm * per_mm))
    if b <= a:
        return 0.0, 0.0
    i = a + int(np.argmax(prof[a:b]))
    return i / per_mm, float(prof[i])


def find_front(img: np.ndarray, dpi: float) -> tuple[tuple[int, int, int, int], float]:
    """Voorkant op een rechtopstaand uitklapvel (flap | rug | voorkant | achterkant), en hoe duidelijk de middelste
    vouw is. Het vel is links langer dan rechts, dus op zijn kop is er op die plek geen vouw: zo is te zien wat boven is."""
    prof = _crease_profile(img, dpi)
    mid, score = _peak(prof, *FOLD_MID_MM)
    if score < FOLD_MIN:
        mid = FOLD_MID_DEFAULT_MM
    spine, s2 = _peak(prof, mid - FOLD_FRONT_MM - 1.5, mid - FOLD_FRONT_MM + 1.5)
    if s2 < FOLD_MIN:
        spine = mid - FOLD_FRONT_MM
    px = dpi / 25.4
    h, w = img.shape[:2]
    # net binnen de vouwen; boven en onder valt het smalle randje weg waar het vel bij de flap inspringt
    x0, x1 = round((spine + 0.5) * px), round((mid - 1.0) * px)
    y0 = round(2.6 * px)
    return (max(0, x0), y0, min(w, x1), h - y0), score


# ---------------------------------------------------------------- disc: rond uitsnijden

DISC_MM = 120.0
HOLE_MM = 15.0


def _fit_circle(pts: np.ndarray) -> tuple[float, float, float]:
    """Kleinste-kwadraten-cirkel door punten (Kåsa)."""
    x, y = pts[:, 0], pts[:, 1]
    A = np.column_stack([x, y, np.ones_like(x)])
    b = x * x + y * y
    c, *_ = np.linalg.lstsq(A, b, rcond=None)
    cx, cy = c[0] / 2, c[1] / 2
    return float(cx), float(cy), float(np.sqrt(max(c[2] + cx * cx + cy * cy, 1.0)))


def find_disc(img: np.ndarray, dpi: float) -> tuple[float, float, float]:
    """Middelpunt en straal (px, volle resolutie) van de buitenrand van een cd. Eerst grof op een verkleinde
    scan, daarna precies: langs 720 stralen de scherpste overgang zoeken en daar een cirkel door passen."""
    gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    h, w = gray.shape
    r_exp = DISC_MM / 2 / 25.4 * dpi
    f = min(1.0, 1000 / max(h, w))
    small = cv2.resize(gray, (max(1, round(w * f)), max(1, round(h * f))), interpolation=cv2.INTER_AREA)
    small = cv2.GaussianBlur(small, (0, 0), 1.5)
    guess = None
    for p2 in (40, 30, 20):
        c = cv2.HoughCircles(small, cv2.HOUGH_GRADIENT, dp=1, minDist=max(small.shape),
                             param1=80, param2=p2, minRadius=int(r_exp * f * 0.85), maxRadius=int(r_exp * f * 1.12))
        if c is not None:
            x, y, r = c[0][0]
            guess = (x / f, y / f, r / f)
            break
    if guess is None:
        bg, thr = _background(img)
        mask = _object_mask(img, bg, close_px=max(9, round(min(h, w) / 60)), thr=thr)
        cnts, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not cnts:
            raise NoArtwork("Geen disc gevonden op de scan.")
        (x, y), r = cv2.minEnclosingCircle(max(cnts, key=cv2.contourArea))
        guess = (x, y, r)
    cx, cy, r0 = guess
    sm = cv2.GaussianBlur(gray, (0, 0), 1.2).astype(np.float32)
    ang = np.linspace(0, 2 * np.pi, 720, endpoint=False)
    # de buitenste duidelijke overgang is de echte rand: bij veel cd's zit buiten de bedrukking nog een
    # smalle doorzichtige rand, die net iets donkerder is dan de achtergrond
    rad = np.arange(min(r0, r_exp) * 0.92, max(r0, r_exp) * 1.06, 0.5, dtype=np.float32)
    xs = (cx + np.outer(np.cos(ang), rad)).astype(np.float32)
    ys = (cy + np.outer(np.sin(ang), rad)).astype(np.float32)
    prof = cv2.remap(sm, xs, ys, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    grad = np.abs(np.diff(prof, axis=1))
    peak = (grad >= np.roll(grad, 1, axis=1)) & (grad >= np.roll(grad, -1, axis=1))
    sig = peak & (grad > np.maximum(3.0, 0.12 * grad.max(axis=1, keepdims=True)))
    sig &= (rad[:-1] <= r_exp * 1.035)[None, :]
    has = sig.any(axis=1)
    k = np.where(has, sig.shape[1] - 1 - np.argmax(sig[:, ::-1], axis=1), np.argmax(grad, axis=1))
    rr = rad[k] + 0.25
    ok = has
    pts = np.column_stack([cx + rr * np.cos(ang), cy + rr * np.sin(ang)])[ok]
    if len(pts) < 60:
        return float(cx), float(cy), float(r0)
    for _ in range(4):  # randen van de tray, krasjes en stof als uitschieters eruit
        fx, fy, fr = _fit_circle(pts)
        res = np.abs(np.hypot(pts[:, 0] - fx, pts[:, 1] - fy) - fr)
        lim = max(1.5, 3.0 * np.median(res))
        keep = res <= lim
        if keep.all() or keep.sum() < 60:
            break
        pts = pts[keep]
    return _fit_circle(pts)


def _row_profile_score(mask: np.ndarray, angle: float) -> float:
    h, w = mask.shape
    M = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    r = cv2.warpAffine(mask, M, (w, h), flags=cv2.INTER_NEAREST)
    rows = r.sum(axis=1).astype(np.float64)
    return float(np.var(rows))


def disc_text_angle(disc: np.ndarray) -> tuple[float | None, str]:
    """Hoek (graden, tegen de klok in) die de tekst op een disclabel recht zet, of None als er geen duidelijke
    tekstrichting is. Werkt zonder tekstherkenning: de regels liggen horizontaal als de rijen van de
    'inktkaart' het scherpst pieken; daarna bepaalt de verhouding van stokken boven en onder de regel
    (b, d, h, l staan vaker boven de regel dan g, p, q, y eronder) of de tekst niet op zijn kop staat."""
    n = disc.shape[0]
    f = 800 / n if n > 800 else 1.0
    small = cv2.resize(disc, (round(n * f), round(n * f)), interpolation=cv2.INTER_AREA) if f < 1 else disc
    g = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY)
    m = g.shape[0]
    c = (m - 1) / 2
    yy, xx = np.mgrid[0:m, 0:m]
    d = np.hypot(xx - c, yy - c) / (m / 2)
    ring = (d > 0.36) & (d < 0.9)  # tussen het doorzichtige middendeel en de rand van de disc
    loc = cv2.absdiff(g, cv2.medianBlur(g, 21))
    mask = ((loc > 45) & ring).astype(np.uint8)
    if mask.sum() < 0.002 * m * m:
        return None, "geen tekst gevonden om op uit te lijnen"
    scores = [(_row_profile_score(mask, a), a) for a in np.arange(0, 180, 2.0)]
    best = max(scores)[1]
    fine = [(_row_profile_score(mask, a), a) for a in np.arange(best - 2, best + 2.01, 0.25)]
    sc, angle = max(fine)
    base = np.median([v for v, _ in scores])
    if sc < base * 1.6:
        return None, "geen duidelijke tekstrichting gevonden"
    # op zijn kop? kijk per tekstregel waar de inkt zit ten opzichte van het midden van de regel
    M = cv2.getRotationMatrix2D((m / 2, m / 2), angle, 1.0)
    r = cv2.warpAffine(mask, M, (m, m), flags=cv2.INTER_NEAREST)
    rows = r.sum(axis=1).astype(np.float64)
    thr = 0.12 * rows.max()
    vote, y = 0.0, 0
    while y < m:
        if rows[y] > thr:
            a = y
            while y < m and rows[y] > thr:
                y += 1
            b = y
            if 4 <= b - a <= 60:
                w = rows[a:b]
                cy = float((np.arange(a, b) * w).sum() / w.sum())
                vote += (cy - (a + b - 1) / 2) / (b - a) * w.sum()
        y += 1
    if vote < 0:
        angle += 180
    angle = (angle + 180) % 360 - 180
    return float(angle), ""


def cut_disc(img: np.ndarray, cx: float, cy: float, r: float, dpi: float, background=(255, 255, 255),
             hole: bool = True) -> tuple[np.ndarray, np.ndarray]:
    """Vierkant rond de disc, alles buiten de buitenrand (en in het middengat) in de achtergrondkleur.
    De rand is zacht (anti-aliased) en ligt een halve pixel binnen de gemeten rand, zodat er geen
    randje achtergrond meekomt."""
    r_in = r - 0.5
    x0, y0 = int(np.floor(cx - r_in)), int(np.floor(cy - r_in))
    size = int(np.ceil(2 * r_in)) + 2
    H, W = img.shape[:2]
    pad = max(0, -x0, -y0, x0 + size - W, y0 + size - H)
    if pad:
        img = cv2.copyMakeBorder(img, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=tuple(int(c) for c in background))
        x0, y0 = x0 + pad, y0 + pad
    crop = img[y0:y0 + size, x0:x0 + size].astype(np.float32)
    lcx, lcy = cx + pad - x0, cy + pad - y0
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    dist = np.sqrt((xx - lcx) ** 2 + (yy - lcy) ** 2)
    alpha = np.clip(r_in - dist + 0.5, 0, 1)  # 1 binnen, 0 buiten, 1 px overgang
    if hole:
        rh = HOLE_MM / 2 / 25.4 * dpi
        alpha = np.minimum(alpha, np.clip(dist - rh + 0.5, 0, 1))
    return apply_alpha(crop, alpha, background), alpha


def apply_alpha(img: np.ndarray, alpha: np.ndarray, background=(255, 255, 255)) -> np.ndarray:
    bg = np.array(background, np.float32)
    a = alpha[..., None]
    out = img.astype(np.float32) * a + bg * (1 - a)
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


def process_disc(img: np.ndarray, dpi: float, override: dict | None, background):
    actions, warnings = [], []
    if override and override.get("crop"):
        det = detect(img, dpi, (DISC_MM, DISC_MM))
        sq, _ = straighten_and_crop(img, det, override.get("angle", 0.0), tuple(override["crop"]), background)
        h, w = sq.shape[:2]
        cx, cy, r = w / 2, h / 2, min(w, h) / 2
        img = sq
        actions.append(["Rondom uitgesneden", "binnen het handmatige kader"])
    else:
        cx, cy, r = find_disc(img, dpi)
    turn = None
    if override and override.get("angle") is not None and not override.get("crop"):
        turn = float(override["angle"])
    elif not (override and override.get("crop")):
        preview, _ = cut_disc(img, cx, cy, r, dpi, background)
        turn, why = disc_text_angle(preview)
        if turn is None:
            actions.append(["Rechtgezet", why])
    if turn:
        M = cv2.getRotationMatrix2D((cx, cy), turn, 1.0)
        img = cv2.warpAffine(img, M, (img.shape[1], img.shape[0]), flags=cv2.INTER_CUBIC,
                             borderMode=cv2.BORDER_CONSTANT, borderValue=tuple(int(v) for v in background))
        actions.append(["Rechtgezet", f"{turn:+.1f}° gedraaid, de tekst op het label staat recht".replace(".", ",")])
    out, alpha = cut_disc(img, cx, cy, r, dpi, background)
    d_mm = 2 * r / dpi * 25.4
    note = f"Ø {d_mm:.1f} mm, precies op de buitenrand".replace(".", ",")
    if not (override and override.get("crop")):
        actions.append(["Rondom uitgesneden", note])
        if abs(d_mm - DISC_MM) > 2.0:
            warnings.append(f"Doorsnede {d_mm:.1f} mm wijkt af van 120 mm: kader controleren")
    actions.append(["Middengat", "wit gemaakt"])
    return out, alpha, actions, warnings, (turn or 0.0)


# ---------------------------------------------------------------- verbeteren

def descreen(img: np.ndarray, dpi: float) -> tuple[np.ndarray, str]:
    """Dempt het drukraster (offset) zodat er bij verkleinen geen moiré ontstaat, en haalt de scherpte van
    randen en tekst daarna voorzichtig terug. Onder 450 dpi is het raster niet zichtbaar en gebeurt er niets."""
    if dpi < 450:
        return img, "overgeslagen: onder 450 dpi is er geen raster te zien"
    sigma = 0.9 * dpi / 600
    soft = cv2.GaussianBlur(img, (0, 0), sigma)
    wide = cv2.GaussianBlur(soft, (0, 0), 2.5 * dpi / 600)
    out = cv2.addWeighted(soft, 1.5, wide, -0.5, 0)
    return out, "drukraster gedempt, randen en tekst weer aangescherpt"


def remove_dust(img: np.ndarray, dpi: float) -> tuple[np.ndarray, int]:
    """Haalt losse stofjes en haartjes weg: kleine vlekjes (tot ca. 0,15 mm) die sterk afwijken van hun
    omgeving en los staan. Alles wat aan tekst of beeld vastzit, zoals de hoek van een letter, blijft staan."""
    gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    px_mm = dpi / 25.4
    small_k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    big = max(9, int(round(0.6 * px_mm)) | 1)
    big_k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (big, big))
    ring = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    max_area = max(4, int(round((0.15 * px_mm) ** 2)))
    hit = np.zeros(gray.shape, bool)
    count = 0
    for small_op, big_op in ((cv2.MORPH_BLACKHAT, cv2.MORPH_CLOSE), (cv2.MORPH_TOPHAT, cv2.MORPH_OPEN)):
        flagged = (cv2.morphologyEx(gray, small_op, small_k) > 60).astype(np.uint8)
        if not flagged.any():
            continue
        # alles wat duidelijk donkerder (of lichter) is dan de omgeving: tekst, lijnen, beeld en stof
        env = cv2.morphologyEx(gray, big_op, big_k).astype(np.int16)
        strong = (env - gray if big_op == cv2.MORPH_CLOSE else gray - env) > 60
        near = cv2.dilate((strong & ~flagged.astype(bool)).astype(np.uint8), ring).astype(bool)
        n, lab, stats, _ = cv2.connectedComponentsWithStats(flagged, connectivity=8)
        if n < 2:
            continue
        touching = np.zeros(n, bool)
        touching[np.unique(lab[near & flagged.astype(bool)])] = True
        keep = np.zeros(n, bool)
        keep[1:] = (stats[1:, cv2.CC_STAT_AREA] <= max_area) & ~touching[1:]
        count += int(keep.sum())
        hit |= keep[lab]
    if not hit.any():
        return img, 0
    med = cv2.medianBlur(img, 5)
    out = img.copy()
    out[hit] = med[hit]
    return out, count


def color_levels(img: np.ndarray) -> tuple[np.ndarray, str]:
    """Witbalans op het (bijna) witte papier, en zwart- en witpunt op 0,1 % van de pixels. Geen extra verzadiging.
    De correctie is begrensd, zodat bewust gekleurd of donker artwork niet wordt 'rechtgetrokken'."""
    h, w = img.shape[:2]
    f = min(1.0, 1200 / max(h, w))
    small = cv2.resize(img, (max(1, round(w * f)), max(1, round(h * f))), interpolation=cv2.INTER_AREA) if f < 1 else img
    px = small.reshape(-1, 3).astype(np.float32)
    lum = px @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    notes = []
    gains = np.ones(3, np.float32)
    bright = px[(lum >= np.percentile(lum, 98)) & (px.max(axis=1) - px.min(axis=1) < 30) & (lum > 190)]
    paper = len(bright) > 0.005 * len(px)
    if paper:
        m = bright.mean(axis=0)
        gains = np.clip(m.mean() / np.maximum(m, 1), 0.92, 1.08)
        if np.abs(gains - 1).max() > 0.01:
            notes.append("witbalans op het papier")
        else:
            gains[:] = 1
    lum = (px * gains) @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    lo, hi = np.percentile(lum, 0.1), np.percentile(lum, 99.9)
    if hi < 200 or not paper:  # geen wit papier in beeld: gekleurd of donker artwork blijft zoals het is
        lo, hi = 0.0, 255.0
    else:
        lo = float(min(lo, 30.0)) if lo > 4 else 0.0
        hi = float(hi) if hi < 251 else 255.0
    if (hi - lo) < 255 * 0.74:  # nooit meer dan ca. 35 % oprekken; het witpunt gaat voor
        lo = max(0.0, hi - 255 * 0.74)
    if lo or hi < 255:
        notes.append(f"zwartpunt {lo:.0f}, witpunt {hi:.0f}")
    if not notes:
        return img, "niets nodig"
    v = np.arange(256, dtype=np.float32)
    chans = []
    for c in range(3):
        lut = np.clip((v * gains[c] - lo) * 255.0 / (hi - lo), 0, 255).astype(np.uint8)
        chans.append(cv2.LUT(img[:, :, c], lut))
    return np.dstack(chans), ", ".join(notes)


def enhance(img: np.ndarray, dpi: float, *, do_descreen: bool = True, do_dust: bool = True,
            do_color: bool = True) -> tuple[np.ndarray, list[list[str]]]:
    actions: list[list[str]] = []
    if do_descreen:
        img, note = descreen(img, dpi)
        actions.append(["Ontrasterd", note])
    if do_dust:
        img, n = remove_dust(img, dpi)
        actions.append(["Stof en vlekjes", f"{n} vlekje{'' if n == 1 else 's'} weggehaald" if n else "niets gevonden"])
    if do_color:
        img, note = color_levels(img)
        actions.append(["Kleur en contrast", note])
    return img, actions


# ---------------------------------------------------------------- opslaan

def _xmp(meta: dict[str, str]) -> bytes:
    def esc(s: str) -> str:
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    title = esc(meta.get("title", ""))
    desc = esc(meta.get("description", ""))
    creator = esc(meta.get("creator", ""))
    date = esc(meta.get("date", ""))
    return (
        '<?xpacket begin="\ufeff" id="W5M0MpCehiHzreSzNTczkc9d"?>'
        '<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        '<rdf:Description rdf:about="" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:xmp="http://ns.adobe.com/xap/1.0/">'
        f'<dc:title><rdf:Alt><rdf:li xml:lang="x-default">{title}</rdf:li></rdf:Alt></dc:title>'
        f'<dc:description><rdf:Alt><rdf:li xml:lang="x-default">{desc}</rdf:li></rdf:Alt></dc:description>'
        f'<dc:creator><rdf:Seq><rdf:li>{creator}</rdf:li></rdf:Seq></dc:creator>'
        f'<xmp:CreateDate>{date}</xmp:CreateDate><xmp:CreatorTool>CD-Artwork-Scanner</xmp:CreatorTool>'
        '</rdf:Description></rdf:RDF></x:xmpmeta><?xpacket end="w"?>'
    ).encode("utf-8")


def save_tiff(img: np.ndarray, path: Path, dpi: float, icc: bytes | None, meta: dict[str, str]) -> None:
    ifd = ImageFileDirectory_v2()
    ifd[270] = meta.get("description", "")
    ifd[305] = "CD-Artwork-Scanner"
    ifd[306] = datetime.now().strftime("%Y:%m:%d %H:%M:%S")
    ifd[700] = _xmp(meta)
    ifd.tagtype[700] = 1  # BYTE
    kw = {"compression": "tiff_lzw", "dpi": (dpi, dpi), "tiffinfo": ifd}
    if icc:
        kw["icc_profile"] = icc
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp.tif")
    Image.fromarray(img).save(tmp, format="TIFF", **kw)
    tmp.replace(path)


def process(original: Path, archive: Path, *, border_px: int = 3, background=(255, 255, 255),
            expected_mm: tuple[float, float] | None = None, override: dict | None = None,
            warn_angle: float = 5.0, max_auto_angle: float = 15.0, warn_size_mm: float = 3.0,
            meta: dict[str, str] | None = None, orient=None, enhance_opts: dict | None = None,
            default_quarter: int = 1, shape: str = "rect", find_cover: bool = False) -> Result:
    """orient(img) -> 1 of 3: kiest de kwartslag als het artwork dwars op de glasplaat lag (bijv. een
    opengeslagen booklet van 240 mm dat alleen in de lengte op een A4-glasplaat past).
    find_cover: uitklapvel van een cd-single; zoekt de voorkant en draait het vel aan de hand van de vouwen rechtop."""
    img, dpi, icc = load(original)
    if shape == "circle":
        return _process_circle(img, dpi, icc, archive, border_px, background, override, meta, enhance_opts)
    det = detect(img, dpi, expected_mm)
    angle = crop = None
    if override:
        angle = override.get("angle")
        crop = tuple(override["crop"]) if override.get("crop") else None
    out, used = straighten_and_crop(img, det, angle, crop, background)
    quarter = None
    if override and override.get("quarter") is not None:
        quarter = int(override["quarter"]) % 4
    elif expected_mm and abs(expected_mm[0] - expected_mm[1]) > 0.1 * max(expected_mm):
        landscape_expected = expected_mm[0] > expected_mm[1]
        if (out.shape[1] > out.shape[0]) != landscape_expected:
            quarter = orient(out) if orient else default_quarter
    quarter = quarter or 0
    front, fold_ok = None, True
    if find_cover and max(out.shape[:2]) / dpi * 25.4 > 200:  # korter: geen opengevouwen vel
        fixed = override is not None and override.get("quarter") is not None
        if not fixed:  # liggend maken; standaard rechtsom, tenzij de vouwen laten zien dat het andersom moet
            quarter = 3 if out.shape[0] > out.shape[1] else 0
        tries = [quarter] if fixed else [quarter, (quarter + 2) % 4]
        found = {q: find_front(np.ascontiguousarray(np.rot90(out, q)), dpi) for q in tries}
        quarter = max(tries, key=lambda q: found[q][1] if found[q][1] >= FOLD_MIN else 0.0)
        front, score = found[quarter]
        fold_ok = score >= FOLD_MIN
    if quarter:
        out = np.ascontiguousarray(np.rot90(out, quarter))
    actions = [["Rechtgezet", f"{used:+.1f}° gedraaid".replace(".", ",") if abs(used) >= 0.05 else "lag al recht"]]
    if quarter:
        actions.append(["Oriëntatie", {1: "kwartslag linksom", 2: "halve slag", 3: "kwartslag rechtsom"}[quarter]])
    if enhance_opts is not None:
        out, more = enhance(out, dpi, **enhance_opts)
    else:
        more = []
    if front:
        fw, fh = ((front[2] - front[0]) / dpi * 25.4, (front[3] - front[1]) / dpi * 25.4)
        more.append(["Voorkant voor cover.jpg", (f"{fw:.0f} × {fh:.0f} mm, " +
                                                 ("tussen de vouwen" if fold_ok else "op de gebruikelijke plek"))])
    out = add_border(out, border_px, background)
    save_tiff(out, archive, dpi, icc, meta or {})
    h, w = out.shape[:2]
    inner = (w - 2 * border_px, h - 2 * border_px)
    mm = (round(inner[0] / dpi * 25.4, 1), round(inner[1] / dpi * 25.4, 1))
    size_note = f"{mm[0]:.1f} × {mm[1]:.1f} mm".replace(".", ",")
    if expected_mm:
        ew, eh = expected_mm
        dev = min(max(abs(mm[0] - ew), abs(mm[1] - eh)), max(abs(mm[0] - eh), abs(mm[1] - ew)))
        size_note += " · klopt met het formaat" if dev <= warn_size_mm else f" · verwacht {ew:.0f} × {eh:.0f} mm"
    actions.append(["Bijgesneden op de rand", size_note])
    actions += more
    warnings: list[str] = []
    if front and not fold_ok:
        warnings.append("Vouwen niet duidelijk gevonden: kijk of het vel rechtop staat (D draait) en of cover.jpg klopt")
    if dpi < 590:
        warnings.append(f"Gescand op {dpi:.0f} dpi in plaats van 600: NAPS2-profiel controleren en opnieuw scannen")
    if not override:
        if det.method == "randen":
            warnings.append("Papier en klep zijn bijna even licht: kader gevonden aan de papierranden, controleren")
        if abs(used) > max_auto_angle:
            warnings.append(f"Hoek {used:+.1f}° is groter dan {max_auto_angle:.0f}°: kader controleren")
        elif abs(used) > warn_angle:
            warnings.append(f"Hoek {used:+.1f}° is groter dan {warn_angle:.0f}°: kader controleren")
        if det.objects > 1:
            warnings.append(f"{det.objects} losse delen op de glasplaat gevonden")
        if expected_mm:
            ew, eh = expected_mm
            d = min(max(abs(mm[0] - ew), abs(mm[1] - eh)), max(abs(mm[0] - eh), abs(mm[1] - ew)))
            if d > warn_size_mm:
                warnings.append(f"Formaat {mm[0]:.1f} × {mm[1]:.1f} mm wijkt af van {ew:.0f} × {eh:.0f} mm")
    return Result(angle=round(used, 2), size_px=(w, h), size_mm=mm, dpi=dpi, warnings=warnings, quarter=quarter,
                  actions=actions, front=front)


def _process_circle(img, dpi, icc, archive, border_px, background, override, meta, enhance_opts) -> Result:
    out, alpha, actions, warnings, turn = process_disc(img, dpi, override, background)
    quarter = int(override["quarter"]) % 4 if override and override.get("quarter") is not None else 0
    if quarter:
        out = np.ascontiguousarray(np.rot90(out, quarter))
        alpha = np.ascontiguousarray(np.rot90(alpha, quarter))
        actions.append(["Oriëntatie", {1: "kwartslag linksom", 2: "halve slag", 3: "kwartslag rechtsom"}[quarter]])
    if enhance_opts is not None:
        enh, more = enhance(out, dpi, **enhance_opts)
        out = apply_alpha(enh, alpha, background)  # verbeteren mag de witte achtergrond niet verkleuren
        actions += more
    if dpi < 590:
        warnings.append(f"Gescand op {dpi:.0f} dpi in plaats van 600: NAPS2-profiel controleren en opnieuw scannen")
    out = add_border(out, border_px, background)
    save_tiff(out, archive, dpi, icc, meta or {})
    h, w = out.shape[:2]
    d = round((w - 2 * border_px) / dpi * 25.4, 1)
    return Result(angle=round(turn, 2), size_px=(w, h), size_mm=(d, d), dpi=dpi, warnings=warnings,
                  quarter=quarter, actions=actions)


# ---------------------------------------------------------------- JPEG-uitvoer (FLAC-tags en Discogs)

def _to_srgb(im: Image.Image) -> Image.Image:
    icc = im.info.get("icc_profile")
    if im.mode != "RGB":
        im = im.convert("RGB")
    if icc:
        try:
            src = ImageCms.ImageCmsProfile(io.BytesIO(icc))
            dst = ImageCms.createProfile("sRGB")
            im = ImageCms.profileToProfile(im, src, dst, outputMode="RGB")
        except Exception:
            pass
    return im


def fold_x(archive: Path, trim: int = 0) -> int:
    """Kolom van de vouw in een opengeslagen booklet (binnen het archiefbeeld zonder rand).
    Zoekt het donkerste smalle lijntje rond het midden; geen duidelijke vouw: precies het midden."""
    with Image.open(archive) as src:
        g = np.asarray(src.convert("L"), dtype=np.float32)
    if trim:
        g = g[trim:-trim, trim:-trim]
    h, w = g.shape
    mid = w // 2
    span = max(3, int(w * 0.03))
    rows = g[int(h * 0.05):int(h * 0.95)]
    col = np.median(rows, axis=0)
    k = max(5, w // 200) | 1
    local = cv2.blur(col.reshape(1, -1), (k * 4 + 1, 1)).ravel() - col  # hoeveel donkerder dan de omgeving
    seg = local[mid - span:mid + span]
    i = int(np.argmax(seg))
    if seg[i] > 4.0:
        return mid - span + i
    return mid


def export_jpeg(archive: Path, out: Path, *, long_side: int = 1600, quality: int = 88,
                max_bytes: int = 4_000_000, box: tuple[int, int, int, int] | None = None,
                trim: int = 0, border: int = 0, sharpen: bool = True) -> dict:
    """trim: rand van het archiefbeeld die eerst weg gaat; box: uitsnede daarbinnen;
    border: witte rand in px die na het verkleinen om de JPEG komt (blijft dus precies zo breed)."""
    with Image.open(archive) as src:
        src.load()
        im = _to_srgb(src.copy())
        if trim:
            im = im.crop((trim, trim, im.width - trim, im.height - trim))
        if box:
            im = im.crop(box)
        w, h = im.size
        f = min(1.0, (long_side - 2 * border) / max(w, h))
        if f < 1:
            im = im.resize((max(1, round(w * f)), max(1, round(h * f))), Image.LANCZOS)
            if sharpen:  # verkleinen maakt iets zachter: licht verscherpen
                from PIL import ImageFilter
                im = im.filter(ImageFilter.UnsharpMask(radius=0.8, percent=45, threshold=2))
        if border:
            framed = Image.new("RGB", (im.width + 2 * border, im.height + 2 * border), (255, 255, 255))
            framed.paste(im, (border, border))
            im = framed
    q = quality
    while True:
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=q, progressive=True, optimize=True, subsampling="4:2:0")
        if buf.tell() <= max_bytes or q <= 40:
            break
        q -= 5
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(buf.getvalue())
    return {"file": out.name, "size": list(im.size), "bytes": buf.tell(), "quality": q}


discogs_jpeg = export_jpeg  # oude naam


def discogs_name(n: int, label: str) -> str:
    s = label.replace("p. ", "p").replace("–", "-")
    s = re.sub(r'[<>:"/\\|?*]', "-", s)
    return f"{n:02d} {s}.jpg"
