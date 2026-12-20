"""Dialogen: nieuwe release, instellingen, NAPS2-profiel en handmatig kader."""
from __future__ import annotations

import subprocess
from pathlib import Path

import cv2
import numpy as np
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPen
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFileDialog, QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QSpinBox, QVBoxLayout)

from cdartwork import imaging, naps2
from cdartwork.config import Settings
from cdartwork.discogs_api import fetch_release
from cdartwork.parts import BOOKLET_TYPES
from cdartwork.project import Release
from cdartwork.ui.widgets import ImageView


class NewReleaseDialog(QDialog):
    def __init__(self, settings: Settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle("Nieuwe release")
        self.setMinimumWidth(520)
        lay = QVBoxLayout(self)

        top = QHBoxLayout()
        self.discogs = QLineEdit(placeholderText="Discogs-releasenummer of link (optioneel)")
        fetch = QPushButton("Ophalen")
        fetch.clicked.connect(self.fetch)
        top.addWidget(self.discogs, 1)
        top.addWidget(fetch)
        lay.addLayout(top)
        self.info = QLabel("")
        self.info.setStyleSheet("color:#9097a3;")
        lay.addWidget(self.info)

        form = QFormLayout()
        self.artist, self.title, self.year = QLineEdit(), QLineEdit(), QLineEdit()
        self.label, self.catno = QLineEdit(), QLineEdit()
        form.addRow("Artiest", self.artist)
        form.addRow("Titel", self.title)
        form.addRow("Jaar", self.year)
        form.addRow("Label", self.label)
        form.addRow("Catalogusnummer", self.catno)
        lay.addLayout(form)

        box = QGroupBox("Wat ga je scannen")
        g = QFormLayout(box)
        self.btype = QComboBox()
        for k, v in BOOKLET_TYPES.items():
            self.btype.addItem(v, k)
        self.btype.setCurrentIndex(3)
        self.pages = QSpinBox(minimum=4, maximum=96, singleStep=4, value=8)
        self.btype.currentIndexChanged.connect(lambda: self.pages.setEnabled(self.btype.currentData() == "stapled"))
        self.inlay = QCheckBox("Inlay (achterkant met ruggen en binnenkant)")
        self.inlay.setChecked(True)
        self.obi = QCheckBox("Obi-strip")
        g.addRow("Booklet", self.btype)
        g.addRow("Aantal pagina's", self.pages)
        g.addRow("", self.inlay)
        g.addRow("", self.obi)
        lay.addWidget(box)

        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Aanmaken")
        bb.accepted.connect(self.check)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.tracklist: list[str] = []
        self.ean = ""
        self.rid = ""

    def fetch(self):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            r = fetch_release(self.discogs.text(), self.settings.discogs_token)
        except Exception as e:  # noqa: BLE001
            QApplication.restoreOverrideCursor()
            self.info.setText(f"Ophalen mislukt: {e}")
            return
        QApplication.restoreOverrideCursor()
        self.artist.setText(r.artist)
        self.title.setText(r.title)
        self.year.setText(r.year)
        self.label.setText(r.label)
        self.catno.setText(r.catno)
        self.tracklist, self.ean, self.rid = r.tracklist, r.ean, r.discogs_id
        self.info.setText(f"Opgehaald: {len(r.tracklist)} tracks" + (f", EAN {r.ean}" if r.ean else ""))

    def check(self):
        if not self.artist.text().strip() or not self.title.text().strip():
            QMessageBox.information(self, "Nieuwe release", "Vul minstens artiest en titel in.")
            return
        self.accept()

    def result_values(self) -> tuple[Release, str, int, bool, bool]:
        rel = Release(artist=self.artist.text().strip(), title=self.title.text().strip(), year=self.year.text().strip(),
                      label=self.label.text().strip(), catno=self.catno.text().strip(), discogs_id=self.rid,
                      ean=self.ean, tracklist=self.tracklist)
        return rel, self.btype.currentData(), self.pages.value(), self.inlay.isChecked(), self.obi.isChecked()


class SettingsDialog(QDialog):
    def __init__(self, s: Settings, parent=None):
        super().__init__(parent)
        self.s = s
        self.setWindowTitle("Instellingen")
        self.setMinimumWidth(560)
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.root = self._path_row(s.archive_root, folder=True)
        self.console = self._path_row(s.naps2_console, folder=False)
        self.profile = QLineEdit(s.naps2_profile)
        self.use_profile = QCheckBox("NAPS2-profiel gebruiken (anders vaste instellingen: WIA, glasplaat, 600 dpi, kleur)")
        self.use_profile.setChecked(s.naps2_use_profile)
        self.border = QSpinBox(minimum=0, maximum=50, value=s.border_px, suffix=" px")
        self.long = QSpinBox(minimum=600, maximum=5000, singleStep=100, value=s.discogs_long_side, suffix=" px")
        self.quality = QSpinBox(minimum=50, maximum=100, value=s.discogs_quality)
        self.maxmb = QDoubleSpinBox(minimum=0.5, maximum=20, singleStep=0.5, value=s.discogs_max_bytes / 1_000_000, suffix=" MB")
        self.split = QCheckBox("Spreads op Discogs als losse pagina's")
        self.split.setChecked(s.discogs_split_spreads)
        self.thr = QSpinBox(minimum=50, maximum=99, value=round(s.ocr_threshold * 100), suffix=" %")
        self.adv = QCheckBox("Na goedkeuren automatisch door naar de volgende scan")
        self.adv.setChecked(s.auto_advance)
        self.exp = QCheckBox("Na de laatste goedkeuring automatisch exporteren naar txt")
        self.exp.setChecked(s.auto_export)
        self.token = QLineEdit(s.discogs_token, echoMode=QLineEdit.Password, placeholderText="optioneel")
        form.addRow("Archiefmap", self.root[0])
        form.addRow("NAPS2.Console.exe", self.console[0])
        form.addRow("NAPS2-profiel", self.profile)
        form.addRow("", self.use_profile)
        form.addRow("Witte rand", self.border)
        form.addRow("Discogs: langste zijde", self.long)
        form.addRow("Discogs: JPEG-kwaliteit", self.quality)
        form.addRow("Discogs: maximaal", self.maxmb)
        form.addRow("", self.split)
        form.addRow("OCR-twijfelgrens", self.thr)
        form.addRow("", self.adv)
        form.addRow("", self.exp)
        form.addRow("Discogs-token", self.token)
        lay.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.save)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _path_row(self, value: str, folder: bool):
        w = QHBoxLayout()
        edit = QLineEdit(value)
        b = QPushButton("Bladeren…")

        def pick():
            if folder:
                p = QFileDialog.getExistingDirectory(self, "Kies map", edit.text())
            else:
                p, _ = QFileDialog.getOpenFileName(self, "Kies NAPS2.Console.exe", edit.text(), "NAPS2.Console.exe (*.exe)")
            if p:
                edit.setText(p)
        b.clicked.connect(pick)
        w.addWidget(edit, 1)
        w.addWidget(b)
        from PySide6.QtWidgets import QWidget
        holder = QWidget()
        holder.setLayout(w)
        w.setContentsMargins(0, 0, 0, 0)
        return holder, edit

    def save(self):
        s = self.s
        root = self.root[1].text().strip()
        from cdartwork.config import can_write
        if root != s.archive_root and not can_write(root):
            QMessageBox.warning(self, "Archiefmap", f"CD Artwork kan niet schrijven in:\n{root}\n\nKies een andere map. "
                                "Documenten, Afbeeldingen en Bureaublad worden vaak geblokkeerd door "
                                "'Beveiligde mappen' in Windows-beveiliging.")
            return
        s.archive_root = root
        s.naps2_console = self.console[1].text().strip()
        s.naps2_profile = self.profile.text().strip() or s.naps2_profile
        s.naps2_use_profile = self.use_profile.isChecked()
        s.border_px = self.border.value()
        s.discogs_long_side = self.long.value()
        s.discogs_quality = self.quality.value()
        s.discogs_max_bytes = int(self.maxmb.value() * 1_000_000)
        s.discogs_split_spreads = self.split.isChecked()
        s.ocr_threshold = self.thr.value() / 100
        s.auto_advance = self.adv.isChecked()
        s.auto_export = self.exp.isChecked()
        s.discogs_token = self.token.text().strip()
        s.save()
        self.accept()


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
            a.setStyleSheet("color:#9097a3;")
            b.setTextInteractionFlags(Qt.TextSelectableByMouse)
            grid.addWidget(a, i, 0)
            grid.addWidget(b, i, 1)
        lay.addLayout(grid)
        tip = QLabel("Tip: leg een vel mat zwart karton op het artwork voordat je de klep sluit. Heeft het artwork zelf "
                     "zwarte randen, gebruik dan wit karton. De app herkent de achtergrond automatisch.")
        tip.setWordWrap(True)
        tip.setStyleSheet("color:#9097a3;")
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
            self.rect_item = self.scene().addRect(r, QPen(QColor("#ff4b2b"), 0))
            self.rect_item.setZValue(10)
            pen = QPen(QColor("#ff4b2b"))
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
        hint.setStyleSheet("color:#9097a3;")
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
