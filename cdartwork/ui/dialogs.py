"""Dialogen: NAPS2-profiel instellen en handmatig kader."""
from __future__ import annotations

import subprocess
from pathlib import Path

import cv2
import numpy as np
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPen
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QDoubleSpinBox, QGridLayout, QHBoxLayout, QLabel,
                               QPushButton, QVBoxLayout)

from cdartwork import imaging, naps2
from cdartwork.config import Settings
from cdartwork.ui import theme
from cdartwork.ui.widgets import ImageView


class ProfileDialog(QDialog):
    """Wordt getoond als het NAPS2-profiel nog niet bestaat."""

    def __init__(self, s: Settings, parent=None):
        super().__init__(parent)
        self.s = s
        self.setWindowTitle("NAPS2-profiel instellen")
        self.setMinimumWidth(560)
        lay = QVBoxLayout(self)
        intro = QLabel(f"Het NAPS2-profiel <b>{s.naps2_profile}</b> bestaat nog niet. Maak het één keer aan in NAPS2 "
                       "(Profielen → Nieuw) met deze instellingen. Zet daarnaast in NAPS2 bij Instellingen → "
                       "Afbeeldingen de TIFF-compressie op LZW.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        grid = QGridLayout()
        for i, (k, v) in enumerate(naps2.PROFILE_SETTINGS):
            a, b = QLabel(k), QLabel(v)
            a.setStyleSheet(f"color:{theme.MUTED};")
            b.setTextInteractionFlags(Qt.TextSelectableByMouse)
            grid.addWidget(a, i, 0)
            grid.addWidget(b, i, 1)
        lay.addLayout(grid)
        tip = QLabel("Tip: leg een vel zwart papier op het artwork voordat je de klep sluit. Heeft het artwork zelf "
                     "zwarte randen, gebruik dan wit papier. De app herkent de achtergrond automatisch.")
        tip.setWordWrap(True)
        tip.setStyleSheet(f"color:{theme.MUTED};")
        lay.addWidget(tip)
        row = QHBoxLayout()
        open_b = QPushButton("NAPS2 openen")
        open_b.clicked.connect(self.open_naps2)
        check_b = QPushButton("Opnieuw controleren")
        check_b.clicked.connect(self.recheck)
        fixed_b = QPushButton("Zonder profiel, vaste instellingen")
        fixed_b.clicked.connect(self.use_fixed)
        row.addWidget(open_b)
        row.addWidget(check_b)
        row.addStretch(1)
        row.addWidget(fixed_b)
        lay.addLayout(row)
        self.status = QLabel("")
        lay.addWidget(self.status)

    def open_naps2(self):
        exe = naps2.gui_exe(self.s.naps2_console)
        try:
            subprocess.Popen([str(exe)])
        except OSError as e:
            self.status.setText(f"Kon NAPS2 niet starten: {e}")

    def recheck(self):
        if naps2.profile_exists(self.s.naps2_profile):
            self.s.naps2_use_profile = True
            self.s.save()
            self.accept()
        else:
            self.status.setText("Profiel nog niet gevonden. Sla het profiel in NAPS2 op en probeer opnieuw.")

    def use_fixed(self):
        self.s.naps2_use_profile = False
        self.s.save()
        self.accept()


class _CropView(ImageView):
    def __init__(self):
        super().__init__()
        self.rect_item = None
        self._start = None

    def set_rect(self, r: QRectF):
        if self.rect_item is None:
            self.rect_item = self.scene().addRect(r, QPen(QColor(theme.BRAND), 0))
            self.rect_item.setZValue(10)
            pen = QPen(QColor(theme.BRAND))
            pen.setWidth(2)
            pen.setCosmetic(True)
            self.rect_item.setPen(pen)
        else:
            self.rect_item.setRect(r)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._start = self.mapToScene(e.position().toPoint())

    def mouseMoveEvent(self, e):
        if self._start is not None:
            p = self.mapToScene(e.position().toPoint())
            self.set_rect(QRectF(self._start, p).normalized())

    def mouseReleaseEvent(self, e):
        self._start = None


class CropDialog(QDialog):
    """Handmatig kader: hoek instellen en een rechthoek trekken over het rechtgezette beeld."""

    def __init__(self, original: Path, override: dict | None, parent=None, expected_mm=None, quarter: int = 0):
        super().__init__(parent)
        self.setWindowTitle("Kader aanpassen")
        self.resize(1000, 720)
        img, dpi, _ = imaging.load(original)
        f = min(1.0, 1600 / max(img.shape[:2]))
        self.small = cv2.resize(img, (round(img.shape[1] * f), round(img.shape[0] * f)), interpolation=cv2.INTER_AREA)
        self.det = imaging.detect(self.small, dpi * f, expected_mm)
        self.quarter = int(override["quarter"]) if override and override.get("quarter") is not None else int(quarter or 0)
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(QLabel("Hoek"))
        self.angle = QDoubleSpinBox(minimum=-45, maximum=45, singleStep=0.1, decimals=2, suffix=" °")
        self.angle.setValue(override["angle"] if override and override.get("angle") is not None else self.det.angle)
        self.angle.valueChanged.connect(self.redraw)
        top.addWidget(self.angle)
        self.turn = QPushButton()
        self.turn.setToolTip("Hoe het archiefbestand gedraaid wordt na het bijsnijden")
        self.turn.clicked.connect(self.next_quarter)
        self._turn_text()
        top.addWidget(self.turn)
        hint = QLabel("Sleep met de muis een kader om het artwork. Alles buiten het kader valt weg.")
        hint.setStyleSheet(f"color:{theme.MUTED};")
        top.addWidget(hint, 1)
        lay.addLayout(top)
        self.view = _CropView()
        lay.addWidget(self.view, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel | QDialogButtonBox.Reset)
        bb.button(QDialogButtonBox.Reset).setText("Automatisch")
        bb.button(QDialogButtonBox.Ok).setText("Toepassen")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        bb.button(QDialogButtonBox.Reset).clicked.connect(self.auto)
        lay.addWidget(bb)
        self.result_override: dict | None = override
        self._initial_crop = override.get("crop") if override else None
        self.redraw()

    def redraw(self):
        a = self.angle.value()
        fill = tuple(int(v) for v in self.det.background)
        rot, M = imaging._rotate_bound(self.small, a, self.det.center, fill, cv2.INTER_LINEAR)
        rot = np.ascontiguousarray(rot)
        h, w = rot.shape[:2]
        qimg = QImage(rot.data, w, h, 3 * w, QImage.Format_RGB888).copy()
        self.view.rect_item = None
        self.view.set_image(qimg)
        if self._initial_crop:
            x0, y0, x1, y1 = self._initial_crop
            r = QRectF(x0 * w, y0 * h, (x1 - x0) * w, (y1 - y0) * h)
        else:
            cx, cy = M @ np.array([self.det.center[0], self.det.center[1], 1.0])
            bw, bh = self.det.size
            r = QRectF(cx - bw / 2, cy - bh / 2, bw, bh)
        self.view.set_rect(r)
        self._initial_crop = None

    def _turn_text(self):
        self.turn.setText({0: "Niet draaien", 1: "Kwartslag linksom ↺", 2: "Halve slag", 3: "Kwartslag rechtsom ↻"}[self.quarter])

    def next_quarter(self):
        self.quarter = (self.quarter + 1) % 4
        self._turn_text()

    def auto(self):
        self.result_override = None
        self.done(2)

    def accept(self):
        w, h = self.view.image_size()
        r = self.view.rect_item.rect() if self.view.rect_item else QRectF(0, 0, w, h)
        crop = [max(0.0, r.left() / w), max(0.0, r.top() / h), min(1.0, r.right() / w), min(1.0, r.bottom() / h)]
        self.result_override = {"angle": self.angle.value(), "crop": crop, "quarter": self.quarter}
        super().accept()
