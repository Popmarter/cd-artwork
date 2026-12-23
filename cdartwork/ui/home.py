"""Startscherm: navigatie, de lijst met projecten en de pagina Standaardacties (met de instellingen)."""
from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QCheckBox, QFileDialog, QFormLayout, QGridLayout,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton, QScrollArea, QSizePolicy, QSpinBox,
                               QStackedWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from cdartwork import __version__, naps2
from cdartwork.project import FLAC, Project, find_projects
from cdartwork.ui import theme
from cdartwork.ui.dialogs import DiscogsDialog
from cdartwork.ui.widgets import badge, card, label, line_icon, load_image

if TYPE_CHECKING:
    from cdartwork.ui.main_window import MainWindow


class Home(QWidget):
    """Navigatie links, inhoud rechts op een afgeronde laag (zoals Windows 11-apps)."""

    def __init__(self, main: "MainWindow"):
        super().__init__()
        self.main = main
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        nav = QWidget(objectName="nav")
        nav.setFixedWidth(220)
        nl = QVBoxLayout(nav)
        nl.setContentsMargins(8, 8, 8, 8)
        nl.setSpacing(4)
        self.group = QButtonGroup(self)
        self.projects_btn = QPushButton("  Projecten", objectName="navItem", checkable=True)
        self.projects_btn.setIcon(line_icon("grid"))
        self.pipeline_btn = QPushButton("  Standaardacties", objectName="navItem", checkable=True)
        self.pipeline_btn.setIcon(line_icon("sliders"))
        for i, b in enumerate((self.projects_btn, self.pipeline_btn)):
            self.group.addButton(b, i)
            nl.addWidget(b)
        nl.addStretch(1)
        ver = label(f"versie {__version__}", "caption")
        ver.setContentsMargins(12, 0, 0, 4)
        nl.addWidget(ver)
        root.addWidget(nav)
        self.stack = QStackedWidget(objectName="layerRounded")
        self.projects = ProjectsPage(main)
        self.pipeline = PipelinePage(main)
        self.stack.addWidget(self.projects)
        self.stack.addWidget(self.pipeline)
        root.addWidget(self.stack, 1)
        self.group.idClicked.connect(self.show_page)
        self.show_page(0)

    def show_page(self, i: int):
        self.group.button(i).setChecked(True)
        self.stack.setCurrentIndex(i)
        (self.projects if i == 0 else self.pipeline).refresh()


# ---------------------------------------------------------------- projecten

class ProjectsPage(QWidget):
    def __init__(self, main: "MainWindow"):
        super().__init__()
        self.main = main
        self.filter = "all"
        self.rows: list[tuple[Path, Project]] = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(40, 32, 40, 24)
        lay.setSpacing(18)
        head = QHBoxLayout()
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addWidget(label("Projecten", "title"))
        col.addWidget(label("Elke cd is één project: een map met originelen, archief, FLAC-tags en "
                            "Discogs-afbeeldingen.", "muted"))
        head.addLayout(col, 1)
        new = QPushButton("  Nieuw project   Ctrl+N", objectName="primary")
        new.setIcon(line_icon("plus", "white"))
        new.setMinimumHeight(36)
        new.clicked.connect(main.new_project)
        head.addWidget(new, 0, Qt.AlignBottom)
        lay.addLayout(head)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.search = QLineEdit(placeholderText="Zoek op artiest of titel")
        self.search.setFixedWidth(320)
        self.search.textChanged.connect(self.fill)
        bar.addWidget(self.search)
        self.chips = QButtonGroup(self)
        self.chip_btns = {}
        for key in ("all", "busy", "done"):
            b = QPushButton("", objectName="chip", checkable=True)
            self.chips.addButton(b)
            self.chip_btns[key] = b
            b.clicked.connect(lambda _c=False, k=key: self.set_filter(k))
            bar.addWidget(b)
        self.chip_btns["all"].setChecked(True)
        bar.addStretch(1)
        other = QPushButton("Map openen…", objectName="subtle")
        other.setToolTip("Een projectmap buiten de archiefmap openen")
        other.clicked.connect(main.open_project_dialog)
        bar.addWidget(other)
        lay.addLayout(bar)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["", "Release", "Verpakking", "Status", "Acties"])
        self.table.verticalHeader().hide()
        self.table.setShowGrid(False)
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setFocusPolicy(Qt.NoFocus)
        h = self.table.horizontalHeader()
        h.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        h.setSectionResizeMode(0, QHeaderView.Fixed)
        h.setSectionResizeMode(1, QHeaderView.Stretch)
        for c, w in ((0, 72), (2, 150), (3, 250), (4, 320)):
            h.setSectionResizeMode(c, QHeaderView.Fixed)
            self.table.setColumnWidth(c, w)
        self.table.verticalHeader().setDefaultSectionSize(72)
        self.table.cellDoubleClicked.connect(lambda r, _c: self.open_row(r))
        lay.addWidget(self.table, 1)
        self.empty = label("Nog geen projecten. Klik op Nieuw project om je eerste cd te scannen.", "muted")
        self.empty.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.empty)
        note = label("Openen: bekijken of een vergeten onderdeel bijscannen. Opnieuw verwerken: de standaardacties "
                     "opnieuw loslaten op de originelen, bijvoorbeeld na een nieuwe instelling. De originelen blijven "
                     "altijd onaangeroerd.", "caption", wrap=True)
        lay.addWidget(note)

    def refresh(self):
        self.rows = []
        for folder in find_projects(Path(self.main.s.archive_root), self.main.s.recent):
            try:
                self.rows.append((folder, Project.load(folder)))
            except (OSError, ValueError, KeyError):
                continue
        self.fill()

    def set_filter(self, key: str):
        self.filter = key
        self.fill()

    def fill(self):
        q = self.search.text().strip().lower()
        n_busy = sum(1 for _, p in self.rows if not p.finished)
        self.chip_btns["all"].setText(f"Alle ({len(self.rows)})")
        self.chip_btns["busy"].setText(f"Bezig ({n_busy})")
        self.chip_btns["done"].setText(f"Afgerond ({len(self.rows) - n_busy})")
        rows = [(f, p) for f, p in self.rows
                if (self.filter == "all" or (self.filter == "done") == p.finished)
                and (not q or q in p.release.display.lower())]
        self.table.setRowCount(len(rows))
        self.shown = rows
        for r, (folder, prj) in enumerate(rows):
            thumb = QLabel()
            thumb.setFixedSize(48, 48)
            thumb.setAlignment(Qt.AlignCenter)
            img = load_image(folder / FLAC / "cover.jpg", 200)
            if img is not None:
                thumb.setPixmap(QPixmap.fromImage(img).scaled(48, 48, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            else:
                thumb.setStyleSheet("background:#DADDE1;border-radius:4px;")
            self.table.setCellWidget(r, 0, _centered(thumb, 12))
            rel = QWidget()
            rl = QVBoxLayout(rel)
            rl.setContentsMargins(8, 0, 8, 0)
            rl.setSpacing(0)
            t = label(prj.release.title or "Zonder titel")
            t.setStyleSheet("font-weight:600;")
            rl.addStretch(1)
            rl.addWidget(t)
            sub = prj.release.artist or "Onbekend"
            if prj.release.catno:
                sub += f" · {prj.release.catno}"
            rl.addWidget(label(sub, "caption"))
            rl.addStretch(1)
            self.table.setCellWidget(r, 1, rel)
            pk = QTableWidgetItem(prj.release.packaging_name)
            pk.setForeground(QColor(theme.INK2))
            self.table.setItem(r, 2, pk)
            ok, done, total = prj.counts()
            st = QWidget()
            sl = QHBoxLayout(st)
            sl.setContentsMargins(8, 0, 16, 0)
            sl.setSpacing(8)
            sl.addWidget(badge("done" if prj.finished else "busy"))
            sl.addWidget(label(f"{total} onderdelen" if prj.finished else f"{ok} van {total} onderdelen", "caption"))
            self.table.setCellWidget(r, 3, st)
            acts = QWidget()
            al = QHBoxLayout(acts)
            al.setContentsMargins(8, 0, 8, 0)
            al.setSpacing(6)
            primary = QPushButton("Openen" if prj.finished else "Verder scannen")
            primary.clicked.connect(lambda _c=False, f=folder: self.main.open_project(f))
            al.addWidget(primary)
            if prj.finished or done:
                again = QPushButton("  Opnieuw verwerken", objectName="subtle")
                again.setIcon(line_icon("redo"))
                again.setToolTip("De standaardacties opnieuw toepassen op de originelen")
                again.clicked.connect(lambda _c=False, f=folder: self.main.reprocess_project(f))
                al.addWidget(again)
            self.table.setCellWidget(r, 4, acts)
        self.table.setVisible(bool(rows))
        self.empty.setVisible(not rows)

    def open_row(self, r: int):
        if 0 <= r < len(self.shown):
            self.main.open_project(self.shown[r][0])


def _centered(w: QWidget, left: int = 0) -> QWidget:
    box = QWidget()
    lay = QHBoxLayout(box)
    lay.setContentsMargins(left, 0, 0, 0)
    lay.addWidget(w)
    lay.addStretch(1)
    return box


# ---------------------------------------------------------------- standaardacties en instellingen

STEPS = [
    ("Origineel vastleggen", "Bewaard zoals gescand, alleen-lezen, met controlegetal. Waarschuwt als het geen 600 dpi is."),
    ("Oriëntatie", "Kwartslag draaien als het onderdeel dwars op de glasplaat lag. Met D draai je het zelf."),
    ("Rechtzetten", "Randen zoeken en een scheve ligging rechtzetten."),
    ("Bijsnijden", "Op de rand van het artwork; een disc wordt rond uitgesneden, met de tekst recht."),
    ("Ontrasteren", "Het drukraster dempen zodat er geen moiré ontstaat bij verkleinen."),
    ("Stof en vlekjes", "Losse stofjes en haartjes weg; niets dat aan tekst of beeld vastzit."),
    ("Kleur en contrast", "Witbalans op het papier, zwart- en witpunt; geen extra verzadiging."),
    ("Uitvoer maken", "Archief-TIFF, en per JPEG verkleinen, licht verscherpen en naar sRGB."),
]


class PipelinePage(QScrollArea):
    def __init__(self, main: "MainWindow"):
        super().__init__()
        self.main = main
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        body = QWidget(objectName="page")
        body.setStyleSheet(f"QWidget#page {{ background:{theme.LAYER}; }}")  # alleen de pagina zelf, niet de knoppen erop
        self.setWidget(body)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(40, 32, 40, 32)
        lay.setSpacing(18)
        lay.addWidget(label("Standaardacties", "title"))
        lay.addWidget(label("Op elke scan, in deze volgorde. Ze werken altijd vanaf het origineel, dus opnieuw "
                            "verwerken geeft geen kwaliteitsverlies.", "muted", wrap=True))
        grid = QGridLayout()
        grid.setSpacing(12)
        for i, (name, text) in enumerate(STEPS):
            f, fl = card((14, 12, 14, 12), 4)
            top = QHBoxLayout()
            n = QLabel(str(i + 1))
            n.setFixedSize(22, 22)
            n.setAlignment(Qt.AlignCenter)
            n.setStyleSheet(f"background:{theme.BRAND_BG};color:{theme.BRAND_FG};border-radius:11px;"
                            "font-weight:600;font-size:9pt;")
            top.addWidget(n)
            t = label(name)
            t.setStyleSheet("font-weight:600;")
            top.addWidget(t, 1)
            fl.addLayout(top)
            fl.addWidget(label(text, "caption", wrap=True))
            fl.addStretch(1)
            grid.addWidget(f, i // 4, i % 4)
        lay.addLayout(grid)

        lay.addWidget(label("Uitvoer per map", "h2"))
        self.specs = QTableWidget(4, 6)
        self.specs.setHorizontalHeaderLabels(["Map", "Formaat", "Kleur", "Afmeting", "Compressie", "Max. grootte"])
        self.specs.verticalHeader().hide()
        self.specs.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.specs.setSelectionMode(QAbstractItemView.NoSelection)
        self.specs.setFocusPolicy(Qt.NoFocus)
        sh = self.specs.horizontalHeader()
        for c in range(6):
            sh.setSectionResizeMode(c, QHeaderView.Stretch if c in (3, 4) else QHeaderView.ResizeToContents)
        sh.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.specs.setWordWrap(True)
        self.specs.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.specs.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.specs.verticalHeader().setDefaultSectionSize(48)
        self.specs.setFixedHeight(48 * 4 + 44)
        lay.addWidget(self.specs)

        lay.addWidget(label("Instellingen", "h2"))
        f, fl = card()
        form = QFormLayout()
        form.setHorizontalSpacing(24)
        form.setVerticalSpacing(10)
        self.root = QLineEdit()
        pick = QPushButton("Kiezen…")
        pick.clicked.connect(self.pick_root)
        form.addRow("Archiefmap", _row(self.root, pick))
        self.discogs_status = label("")
        self.discogs_status.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        link = QPushButton("Koppelen…")
        link.clicked.connect(self.link_discogs)
        form.addRow("Discogs-collectie", _row(self.discogs_status, link))
        self.console = QLineEdit()
        pick2 = QPushButton("Kiezen…")
        pick2.clicked.connect(self.pick_console)
        form.addRow("NAPS2.Console.exe", _row(self.console, pick2))
        self.profile = QLineEdit()
        form.addRow("NAPS2-profiel", self.profile)
        self.naps_status = label("", "caption", wrap=True)
        form.addRow("", self.naps_status)
        self.c_descreen = QCheckBox("Ontrasteren (drukraster dempen)")
        self.c_dust = QCheckBox("Stof en vlekjes weghalen")
        self.c_color = QCheckBox("Kleur en contrast (witbalans, zwart- en witpunt)")
        form.addRow("Verbeteren", self.c_descreen)
        form.addRow("", self.c_dust)
        form.addRow("", self.c_color)
        self.flac_side = QSpinBox(minimum=500, maximum=3000, singleStep=100, suffix=" px")
        self.flac_q = QSpinBox(minimum=60, maximum=100, suffix=" %")
        form.addRow("FLAC-tags", _row(label("lange zijde"), self.flac_side, label("kwaliteit"), self.flac_q))
        self.disc_side = QSpinBox(minimum=600, maximum=4000, singleStep=100, suffix=" px")
        self.disc_q = QSpinBox(minimum=60, maximum=100, suffix=" %")
        form.addRow("Discogs", _row(label("lange zijde"), self.disc_side, label("kwaliteit"), self.disc_q))
        self.border = QSpinBox(minimum=0, maximum=30, suffix=" px")
        form.addRow("Witte rand", self.border)
        self.disc_border = QSpinBox(minimum=0, maximum=200, suffix=" px")
        self.disc_border.setToolTip("Witte rand om de rond uitgesneden disc, in het archief en in elke JPEG")
        form.addRow("Witte rand rond de disc", self.disc_border)
        fl.addLayout(form)
        save = QPushButton("Opslaan", objectName="primary")
        save.clicked.connect(self.save)
        fl.addWidget(save, 0, Qt.AlignRight)
        lay.addWidget(f)
        lay.addStretch(1)

    def refresh(self):
        s = self.main.s
        self.root.setText(s.archive_root)
        self.show_discogs()
        self.console.setText(s.naps2_console)
        self.profile.setText(s.naps2_profile)
        self.c_descreen.setChecked(s.descreen)
        self.c_dust.setChecked(s.dust)
        self.c_color.setChecked(s.color)
        self.flac_side.setValue(s.flac_long_side)
        self.flac_q.setValue(s.flac_quality)
        self.disc_side.setValue(s.discogs_long_side)
        self.disc_q.setValue(s.discogs_quality)
        self.border.setValue(s.border_px)
        self.disc_border.setValue(s.disc_border_px)
        if not Path(s.naps2_console).is_file():
            self.naps_status.setText("NAPS2 is niet gevonden. Installeer NAPS2 (naps2.com) of kies het pad.")
        elif not naps2.profile_exists(s.naps2_profile):
            self.naps_status.setText("NAPS2 gevonden; het profiel bestaat nog niet. De app helpt je bij de eerste scan.")
        else:
            probs = naps2.profile_problems(s.naps2_profile)
            self.naps_status.setText("Profiel in orde." if not probs else " ".join(probs))
        rows = [
            ("1 Originelen", "TIFF", "24-bit, scannerprofiel", "600 dpi, hele scanvlak", "zonder verlies (LZW)", "geen"),
            ("2 Archief", "TIFF", "24-bit, profiel ingebed", "600 dpi, bijgesneden", "zonder verlies (LZW)", "geen"),
            ("3 FLAC-tags", "JPEG", "sRGB", f"lange zijde {s.flac_long_side} px", f"kwaliteit {s.flac_quality}",
             f"{s.flac_max_bytes / 1e6:.0f} MB"),
            ("4 Discogs", "JPEG", "sRGB", f"lange zijde {s.discogs_long_side} px, min. {s.discogs_min_width} px breed",
             f"kwaliteit {s.discogs_quality}, lager tot het past", f"{s.discogs_max_bytes / 1e6:.0f} MB"),
        ]
        for r, row in enumerate(rows):
            for c, v in enumerate(row):
                it = QTableWidgetItem(v)
                if c == 0:
                    f = it.font()
                    f.setBold(True)
                    it.setFont(f)
                self.specs.setItem(r, c, it)

    def show_discogs(self):
        s = self.main.s
        self.discogs_status.setText(f"Verbonden als {s.discogs_user} · map {s.discogs_folder_name}" if s.discogs_ready
                                    else "Nog niet gekoppeld; nodig voor een nieuw project")

    def link_discogs(self):
        if DiscogsDialog(self.main.s, self).exec():
            self.show_discogs()
            self.main.new_page.collection_changed()

    def pick_root(self):
        d = QFileDialog.getExistingDirectory(self, "Archiefmap kiezen", self.root.text() or str(Path.home()))
        if d:
            self.root.setText(d)

    def pick_console(self):
        f, _ = QFileDialog.getOpenFileName(self, "NAPS2.Console.exe", self.console.text(), "NAPS2.Console.exe (*.exe)")
        if f:
            self.console.setText(f)

    def save(self):
        s = self.main.s
        changed_output = (s.flac_long_side, s.flac_quality, s.discogs_long_side, s.discogs_quality, s.border_px,
                          s.disc_border_px) != (
            self.flac_side.value(), self.flac_q.value(), self.disc_side.value(), self.disc_q.value(),
            self.border.value(), self.disc_border.value())
        changed_actions = (s.descreen, s.dust, s.color) != (self.c_descreen.isChecked(), self.c_dust.isChecked(),
                                                             self.c_color.isChecked())
        s.archive_root = self.root.text().strip() or s.archive_root
        s.naps2_console = self.console.text().strip()
        s.naps2_profile = self.profile.text().strip() or s.naps2_profile
        s.descreen, s.dust, s.color = (self.c_descreen.isChecked(), self.c_dust.isChecked(), self.c_color.isChecked())
        s.flac_long_side, s.flac_quality = self.flac_side.value(), self.flac_q.value()
        s.discogs_long_side, s.discogs_quality = self.disc_side.value(), self.disc_q.value()
        s.border_px = self.border.value()
        s.disc_border_px = self.disc_border.value()
        s.save()
        self.refresh()
        msg = "Instellingen opgeslagen"
        if changed_actions or changed_output:
            msg += ". Bestaande projecten veranderen pas als je ze opnieuw verwerkt"
        self.main.toast(msg)


def _row(*widgets) -> QWidget:
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(8)
    for x in widgets:
        lay.addWidget(x, 1 if isinstance(x, QLineEdit) else 0)
    if not any(isinstance(x, QLineEdit) for x in widgets):
        lay.addStretch(1)
    return w


def open_folder(path: Path):
    try:
        os.startfile(path)  # type: ignore[attr-defined]
    except (AttributeError, OSError):
        pass
