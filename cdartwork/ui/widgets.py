"""Herbruikbare widgets: beeldweergave, melding, kaart, label, glasplaat-tekening en de achtergrondwachtrij."""
from __future__ import annotations

import queue
import traceback
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QIcon, QImage, QImageReader, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QFrame, QGraphicsPixmapItem, QGraphicsRectItem, QGraphicsScene, QGraphicsView,
                               QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget)

from cdartwork.ui import theme

QImageReader.setAllocationLimit(1024)  # MB; scans van 600 dpi zijn groot

_cache: dict[tuple[str, float, int], QImage] = {}


def load_image(path: Path, max_side: int = 2400) -> QImage | None:
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return None
    key = (str(path), mtime, max_side)
    if key in _cache:
        return _cache[key]
    r = QImageReader(str(path))
    r.setAutoTransform(True)
    size = r.size()
    if size.isValid() and max(size.width(), size.height()) > max_side:
        f = max_side / max(size.width(), size.height())
        r.setScaledSize(QSize(max(1, round(size.width() * f)), max(1, round(size.height() * f))))
    img = r.read()
    if img.isNull():
        return None
    if len(_cache) > 40:
        _cache.clear()
    _cache[key] = img
    return img


def thumb_icon(path: Path, side: int = 40) -> QIcon:
    img = load_image(path, 400)
    if img is None:
        return QIcon()
    return QIcon(QPixmap.fromImage(img.scaled(side, side, Qt.KeepAspectRatio, Qt.SmoothTransformation)))


class ImageView(QGraphicsView):
    """Toont een afbeelding passend in het venster, met optionele kaders (fracties van het beeld)."""
    clicked = Signal(float, float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setScene(QGraphicsScene(self))
        self.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self.setBackgroundBrush(QColor(theme.STAGE))
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._pix: QGraphicsPixmapItem | None = None
        self._boxes: list[QGraphicsRectItem] = []
        self._msg = ""

    def set_image(self, img: QImage | None, message: str = "") -> None:
        sc = self.scene()
        sc.clear()
        self._boxes = []
        self._pix = None
        self._msg = message
        if img is not None and not img.isNull():
            self._pix = sc.addPixmap(QPixmap.fromImage(img))
            self._pix.setTransformationMode(Qt.SmoothTransformation)
            sc.setSceneRect(QRectF(img.rect()).adjusted(-20, -20, 20, 20))
        else:
            sc.setSceneRect(QRectF(0, 0, 10, 10))
        self.fit()
        self.viewport().update()

    def image_size(self) -> tuple[int, int]:
        if not self._pix:
            return 0, 0
        r = self._pix.pixmap().rect()
        return r.width(), r.height()

    def set_boxes(self, boxes: list[tuple[list[float], str]]) -> None:
        """boxes: [([x0,y0,x1,y1] als fracties, kleur), ...]"""
        for b in self._boxes:
            self.scene().removeItem(b)
        self._boxes = []
        w, h = self.image_size()
        if not w:
            return
        for bb, color in boxes:
            c = QColor(color)
            item = self.scene().addRect(QRectF(bb[0] * w, bb[1] * h, (bb[2] - bb[0]) * w, (bb[3] - bb[1]) * h),
                                        QPen(c, 2 / max(self.transform().m11(), 0.05)))
            fill = QColor(c)
            fill.setAlpha(28)
            item.setBrush(QBrush(fill))
            self._boxes.append(item)

    def fit(self) -> None:
        if self._pix:
            self.fitInView(self.sceneRect(), Qt.KeepAspectRatio)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.fit()

    def drawForeground(self, painter: QPainter, rect: QRectF) -> None:
        if self._pix or not self._msg:
            return
        painter.save()
        painter.resetTransform()
        painter.setPen(QColor(theme.MUTED))
        f = painter.font()
        f.setPointSize(11)
        painter.setFont(f)
        r = self.viewport().rect().adjusted(40, 40, -40, -40)
        painter.drawText(r, Qt.AlignCenter | Qt.TextWordWrap, self._msg)
        painter.restore()

    def mousePressEvent(self, e):
        if self._pix and e.button() == Qt.LeftButton:
            p = self.mapToScene(e.position().toPoint())
            w, h = self.image_size()
            self.clicked.emit(p.x() / w, p.y() / h)
        super().mousePressEvent(e)


class Toast(QFrame):
    """Korte melding onderin het venster, met optioneel een actieknop."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("toast")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 8, 8, 8)
        self.label = QLabel()
        self.btn = QPushButton()
        self.btn.hide()
        lay.addWidget(self.label)
        lay.addWidget(self.btn)
        self.timer = QTimer(self, singleShot=True, timeout=self.hide)
        self._cb = None
        self.btn.clicked.connect(self._click)
        self.hide()

    def _click(self):
        if self._cb:
            self._cb()
        self.hide()

    def show_message(self, text: str, action: str = "", callback=None, ms: int = 3500) -> None:
        self.label.setText(text)
        self._cb = callback
        self.btn.setVisible(bool(action))
        self.btn.setText(action)
        self.adjustSize()
        p = self.parentWidget()
        self.move((p.width() - self.width()) // 2, p.height() - self.height() - 40)
        self.raise_()
        self.show()
        self.timer.start(ms if not action else max(ms, 7000))


class Worker(QThread):
    """Eén wachtrij voor zwaar werk (verwerken, uitvoermappen), zodat scannen nooit hoeft te wachten."""
    done = Signal(str, str, object, str)  # soort, part_id, resultaat, foutmelding
    busy = Signal(int)

    def __init__(self):
        super().__init__()
        self.q: queue.Queue = queue.Queue()
        self._stop = False
        self.active = False

    def submit(self, kind: str, part_id: str, fn) -> None:
        self.q.put((kind, part_id, fn))
        self.busy.emit(self.q.qsize())

    def pending(self) -> int:
        return self.q.qsize() + (1 if self.active else 0)

    def stop(self) -> None:
        self._stop = True
        self.q.put(None)

    def run(self) -> None:
        while not self._stop:
            item = self.q.get()
            if item is None:
                break
            kind, pid, fn = item
            self.active = True
            try:
                res, err = fn(), ""
            except Exception as e:  # noqa: BLE001 - fout wordt aan de gebruiker getoond
                res, err = None, f"{e}"
                traceback.print_exc()
            self.active = False
            self.done.emit(kind, pid, res, err)
            self.busy.emit(self.q.qsize())


# ---------------------------------------------------------------- bouwstenen

def card(margins=(20, 18, 20, 18), spacing: int = 12) -> tuple[QFrame, QVBoxLayout]:
    f = QFrame(objectName="card")
    lay = QVBoxLayout(f)
    lay.setContentsMargins(*margins)
    lay.setSpacing(spacing)
    return f, lay


def label(text: str = "", name: str = "", wrap: bool = False) -> QLabel:
    lb = QLabel(text)
    if name:
        lb.setObjectName(name)
    lb.setWordWrap(wrap)
    return lb


BADGES = {
    "todo": ("Nog scannen", "#F5F5F5", theme.MUTED),
    "scanning": ("Scannen…", theme.BRAND_BG, theme.BRAND_FG),
    "processing": ("Verwerken…", theme.BRAND_BG, theme.BRAND_FG),
    "review": ("Controleren", theme.WARN_BG, theme.WARN),
    "ok": ("Goedgekeurd", theme.OK_BG, theme.OK),
    "error": ("Fout", theme.DANGER_BG, theme.DANGER),
    "busy": ("Bezig", theme.WARN_BG, theme.WARN),
    "done": ("Afgerond", theme.OK_BG, theme.OK),
}


def badge(kind: str, text: str = "") -> QLabel:
    t, bg, fg = BADGES.get(kind, BADGES["todo"])
    lb = QLabel(text or t)
    lb.setStyleSheet(f"background:{bg};color:{fg};border-radius:10px;padding:2px 9px;font-size:9pt;")
    lb.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
    return lb


def line_icon(kind: str, color: str = theme.INK, size: int = 16) -> QIcon:
    """Eenvoudige lijn-iconen in Fluent-stijl, getekend zodat er geen icoonbestanden nodig zijn."""
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(2 * size / 16, 2 * size / 16)
    pen = QPen(QColor(color), 1.3)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    if kind == "grid":
        for x, y in ((2, 2), (9, 2), (2, 9), (9, 9)):
            p.drawRoundedRect(QRectF(x, y, 5, 5), 1, 1)
    elif kind == "sliders":
        for y, x in ((4, 5), (8, 11), (12, 7)):
            p.drawLine(QPointF(2, y), QPointF(14, y))
            p.setBrush(QColor(theme.WINDOW))
            p.drawEllipse(QPointF(x, y), 1.6, 1.6)
            p.setBrush(Qt.NoBrush)
    elif kind == "plus":
        p.drawLine(QPointF(8, 3), QPointF(8, 13))
        p.drawLine(QPointF(3, 8), QPointF(13, 8))
    elif kind == "folder":
        from PySide6.QtGui import QPolygonF
        p.drawPolygon(QPolygonF([QPointF(1.5, 4), QPointF(6, 4), QPointF(7.5, 5.5), QPointF(14.5, 5.5),
                                 QPointF(14.5, 13), QPointF(1.5, 13)]))
    elif kind == "redo":
        p.drawArc(QRectF(3, 3, 10, 10), 30 * 16, 300 * 16)
        p.drawLine(QPointF(13, 2), QPointF(13, 5.5))
        p.drawLine(QPointF(13, 5.5), QPointF(9.5, 5.5))
    elif kind == "back":
        p.drawLine(QPointF(10, 3), QPointF(5, 8))
        p.drawLine(QPointF(5, 8), QPointF(10, 13))
    elif kind == "scanner":
        p.drawRoundedRect(QRectF(1.5, 6, 13, 7), 1.5, 1.5)
        p.drawLine(QPointF(3.5, 6), QPointF(3.5, 3.5))
        p.drawLine(QPointF(3.5, 3.5), QPointF(12.5, 3.5))
        p.drawLine(QPointF(12.5, 3.5), QPointF(12.5, 6))
        p.drawLine(QPointF(4.5, 9.5), QPointF(11.5, 9.5))
    elif kind == "check":
        p.drawLine(QPointF(3.5, 8.5), QPointF(6.5, 11.5))
        p.drawLine(QPointF(6.5, 11.5), QPointF(12.5, 4.5))
    elif kind == "rotate":
        p.drawArc(QRectF(3, 3, 10, 10), 90 * 16, 270 * 16)
        p.drawLine(QPointF(8, 3), QPointF(10.5, 1))
        p.drawLine(QPointF(8, 3), QPointF(10.5, 5))
    elif kind == "crop":
        p.drawLine(QPointF(4, 1.5), QPointF(4, 12))
        p.drawLine(QPointF(4, 12), QPointF(14.5, 12))
        p.drawLine(QPointF(1.5, 4), QPointF(12, 4))
        p.drawLine(QPointF(12, 4), QPointF(12, 14.5))
    p.end()
    pm.setDevicePixelRatio(2)
    return QIcon(pm)


class StatusDot(QLabel):
    """Rondje met vinkje, nummer of leeg, voor de stappenlijst."""

    def __init__(self, text: str, state: str):
        super().__init__(text)
        self.setFixedSize(24, 24)
        self.setAlignment(Qt.AlignCenter)
        styles = {
            "ok": f"background:{theme.OK};color:white;border-radius:12px;font-weight:600;",
            "now": f"background:{theme.BRAND};color:white;border-radius:12px;font-weight:600;",
            "review": f"background:{theme.WARN_BG};color:{theme.WARN};border:1px solid #E8B89A;border-radius:12px;"
                      "font-weight:600;",
            "error": f"background:{theme.DANGER};color:white;border-radius:12px;font-weight:600;",
            "todo": f"background:white;color:{theme.MUTED};border:1px solid #8A8A8A;border-radius:12px;",
        }
        self.setStyleSheet(styles.get(state, styles["todo"]) + "font-size:9pt;")


class GlassDiagram(QWidget):
    """Bovenaanzicht van de glasplaat (het scanvlak van het NAPS2-profiel) met de plek waar het onderdeel komt."""

    def __init__(self, glass_mm=(260.0, 160.0)):
        super().__init__()
        self.default_glass = self.glass = glass_mm
        self.item_mm: tuple[float, float] | None = None
        self.label = ""
        self.round = False
        self.setMinimumSize(420, 280)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_item(self, size_mm, label: str, round_: bool = False):
        self.item_mm = size_mm
        # een lang uitklapvel past alleen in de lengte op de hele glasplaat (A4)
        self.glass = (216.0, 297.0) if size_mm and max(size_mm) > self.default_glass[0] else self.default_glass
        self.label = label
        self.round = round_
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        gw, gh = self.glass
        pad = 28
        f = min((self.width() - 2 * pad) / gw, (self.height() - 2 * pad - 10) / gh)
        W, H = gw * f, gh * f
        x0, y0 = (self.width() - W) / 2, max(pad + 6, (self.height() - H) / 2)
        glass = QRectF(x0, y0, W, H)
        p.setPen(QPen(QColor("#9AA3AD"), 2))
        p.setBrush(QColor("#E9ECEF"))
        p.drawRoundedRect(glass, 6, 6)
        # hoekmarkering linksboven
        red = QPen(QColor(theme.DANGER), 3)
        p.setPen(red)
        p.drawLine(QPointF(x0, y0 + 22), QPointF(x0, y0))
        p.drawLine(QPointF(x0, y0), QPointF(x0 + 22, y0))
        p.setPen(QColor(theme.INK2))
        fnt = p.font()
        fnt.setPointSizeF(8.5)
        p.setFont(fnt)
        p.drawText(QRectF(x0, y0 - 24, W, 18), Qt.AlignLeft | Qt.AlignVCenter, "◤ hoekmarkering van de scanner")
        if self.item_mm:
            iw, ih = self.item_mm
            r = QRectF(x0 + 6, y0 + 6, min(iw, gw - 4) * f, min(ih, gh - 4) * f)
            pen = QPen(QColor(theme.BRAND), 2, Qt.DashLine)
            p.setPen(pen)
            p.setBrush(QColor(15, 108, 189, 22))
            if self.round:
                p.drawEllipse(r)
            else:
                p.drawRect(r)
            p.setPen(QColor(theme.BRAND_FG))
            fnt.setPointSizeF(10)
            fnt.setBold(True)
            p.setFont(fnt)
            p.drawText(r.adjusted(0, -10, 0, -10), Qt.AlignCenter, self.label)
            fnt.setBold(False)
            fnt.setPointSizeF(9)
            p.setFont(fnt)
            dims = f"{iw:.0f} × {ih:.0f} mm" if not self.round else f"Ø {iw:.0f} mm"
            p.drawText(r.adjusted(0, 16, 0, 16), Qt.AlignCenter, dims)
        p.end()


class FlowLayoutRow(QWidget):
    """Rij knoppen die niet uitrekt."""

    def __init__(self, widgets: list[QWidget], spacing: int = 8):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(spacing)
        for w in widgets:
            lay.addWidget(w)
        lay.addStretch(1)
