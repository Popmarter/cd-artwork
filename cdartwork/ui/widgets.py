"""Herbruikbare widgets: beeldweergave, melding, rij in de onderdelenlijst en de achtergrondwachtrij."""
from __future__ import annotations

import queue
import traceback
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QIcon, QImage, QImageReader, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QFrame, QGraphicsPixmapItem, QGraphicsRectItem, QGraphicsScene, QGraphicsView,
                               QHBoxLayout, QLabel, QPushButton, QToolButton, QVBoxLayout, QWidget)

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
        painter.setPen(QColor("#c8ccd4"))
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


STATUS_TEXT = {"todo": "Nog scannen", "scanning": "Scannen…", "processing": "Verwerken…", "ok": "Verwerkt",
               "check": "Controleren", "error": "Fout"}
STATUS_COLOR = {"todo": "#4a4f58", "scanning": theme.ACCENT, "processing": theme.ACCENT, "ok": theme.OK,
                "check": theme.WARN, "error": "#d23b3b"}


class PartRow(QWidget):
    delete_clicked = Signal(str)

    def __init__(self, part_id: str, label: str, status: str, icon: QIcon, ocr_status: str = ""):
        super().__init__()
        self.part_id = part_id
        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 4, 2, 4)
        lay.setSpacing(9)
        th = QLabel()
        th.setFixedSize(38, 38)
        th.setAlignment(Qt.AlignCenter)
        th.setStyleSheet("background:#30343b;border-radius:3px;")
        if not icon.isNull():
            th.setPixmap(icon.pixmap(38, 38))
        lay.addWidget(th)
        col = QVBoxLayout()
        col.setSpacing(0)
        name = QLabel(label)
        sub_txt = STATUS_TEXT.get(status, status)
        if ocr_status == "approved":
            sub_txt += " · tekst ✓"
        sub = QLabel(sub_txt)
        sub.setProperty("muted", True)
        sub.setStyleSheet(f"color:{theme.MUTED};font-size:9pt;")
        col.addWidget(name)
        col.addWidget(sub)
        lay.addLayout(col, 1)
        dot = QLabel()
        dot.setFixedSize(9, 9)
        dot.setStyleSheet(f"background:{STATUS_COLOR.get(status, '#4a4f58')};border-radius:4px;")
        lay.addWidget(dot)
        self.del_btn = QToolButton()
        self.del_btn.setText("🗑")
        self.del_btn.setToolTip("Verwijderen (Delete)")
        self.del_btn.setStyleSheet(f"color:{theme.MUTED};font-size:11pt;")
        self.del_btn.clicked.connect(lambda: self.delete_clicked.emit(self.part_id))
        lay.addWidget(self.del_btn)

    def sizeHint(self):
        return QSize(220, 50)


class Worker(QThread):
    """Eén wachtrij voor zwaar werk (verwerken, OCR, Discogs), zodat scannen nooit hoeft te wachten."""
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
