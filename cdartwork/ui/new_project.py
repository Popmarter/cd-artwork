"""Nieuw project: release, verpakking en de lijst onderdelen die gescand gaan worden."""
from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLineEdit,
                               QPushButton, QScrollArea, QVBoxLayout, QWidget)

from cdartwork import naps2
from cdartwork.parts import DEFAULT_PAGES, KINDS, PACKAGES, Part, checklist
from cdartwork.project import Release
from cdartwork.ui.widgets import card, label, line_icon

if TYPE_CHECKING:
    from cdartwork.ui.main_window import MainWindow


class PagesBox(QComboBox):
    """Aantal bookletpagina's: geen, los blad, gevouwen of een geniet boekje."""

    def __init__(self):
        super().__init__()
        self.addItem("Geen booklet", 0)
        self.addItem("Los blad (voor- en achterkant)", 2)
        self.addItem("Gevouwen, 4 pagina's", 4)
        for n in (8, 12, 16, 20, 24, 28, 32, 40, 48, 64):
            self.addItem(f"Boekje, {n} pagina's", n)

    def value(self) -> int:
        return int(self.currentData())

    def setValue(self, n: int):
        i = self.findData(n)
        self.setCurrentIndex(i if i >= 0 else 0)


class NewProjectPage(QWidget):
    def __init__(self, main: "MainWindow"):
        super().__init__()
        self.main = main
        self.parts: list[Part] = []
        self.checks: list[QCheckBox] = []
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        layer = QWidget(objectName="layer")
        outer.addWidget(layer, 1)
        lay = QVBoxLayout(layer)
        lay.setContentsMargins(40, 20, 40, 16)
        lay.setSpacing(14)
        crumbs = QHBoxLayout()
        back = QPushButton("Projecten", objectName="link")
        back.clicked.connect(main.show_home)
        crumbs.addWidget(back)
        crumbs.addWidget(label("›  Nieuw project", "muted"))
        crumbs.addStretch(1)
        lay.addLayout(crumbs)
        lay.addWidget(label("Nieuw project", "title"))

        body = QHBoxLayout()
        body.setSpacing(24)
        left = QVBoxLayout()
        left.setSpacing(16)

        rel, rl = card()
        rl.addWidget(label("Release", "h2"))
        g = QGridLayout()
        g.setHorizontalSpacing(12)
        g.setVerticalSpacing(4)
        self.artist, self.title, self.year = QLineEdit(), QLineEdit(), QLineEdit()
        self.catno, self.discogs = QLineEdit(), QLineEdit()
        self.discogs.setPlaceholderText("bijv. 1234567 of een link")
        fetch = QPushButton("Ophalen")
        fetch.setToolTip("Artiest, titel, jaar en catalogusnummer ophalen bij Discogs")
        fetch.clicked.connect(self.fetch)
        dl = QHBoxLayout()
        dl.setSpacing(6)
        dl.addWidget(self.discogs, 1)
        dl.addWidget(fetch)
        fields = [("Artiest", self.artist, 0, 0), ("Titel", self.title, 0, 1), ("Jaar", self.year, 2, 0),
                  ("Catalogusnummer", self.catno, 2, 1)]
        for text, w, r, c in fields:
            g.addWidget(label(text), r, c)
            g.addWidget(w, r + 1, c)
            w.textChanged.connect(self.update_folder)
        g.addWidget(label("Discogs-release (optioneel, vult de velden)"), 4, 0, 1, 2)
        g.addLayout(dl, 5, 0, 1, 2)
        rl.addLayout(g)
        self.fetch_msg = label("", "caption")
        rl.addWidget(self.fetch_msg)
        left.addWidget(rel)

        pk, pl = card()
        pl.addWidget(label("Verpakking", "h2"))
        prow = QHBoxLayout()
        prow.setSpacing(8)
        self.packs = QButtonGroup(self)
        for key, name in PACKAGES.items():
            b = QPushButton(name, objectName="pack", checkable=True)
            b.setMinimumHeight(56)
            b.setProperty("key", key)
            self.packs.addButton(b)
            prow.addWidget(b)
        self.packs.buttonClicked.connect(self.on_pack)
        pl.addLayout(prow)
        opts = QHBoxLayout()
        opts.setSpacing(10)
        opts.addWidget(label("Booklet"))
        self.pages = PagesBox()
        self.pages.currentIndexChanged.connect(self.rebuild)
        opts.addWidget(self.pages)
        self.disc = QCheckBox("Disc (label) scannen")
        self.disc.setChecked(True)
        self.disc.toggled.connect(self.rebuild)
        opts.addSpacing(16)
        opts.addWidget(self.disc)
        opts.addStretch(1)
        pl.addLayout(opts)
        self.naps = QFrame()
        nl = QHBoxLayout(self.naps)
        nl.setContentsMargins(12, 8, 12, 8)
        self.naps_text = label("", wrap=True)
        nl.addWidget(self.naps_text, 1)
        pl.addWidget(self.naps)
        left.addWidget(pk)
        left.addStretch(1)
        lw = QWidget()
        lw.setLayout(left)
        lw.setFixedWidth(540)
        body.addWidget(lw)

        right, self.right_l = card()
        self.right_l.addWidget(label("Te scannen onderdelen", "h2"))
        self.right_hint = label("", "muted", wrap=True)
        self.right_l.addWidget(self.right_hint)
        self.list_box = QVBoxLayout()
        self.list_box.setSpacing(0)
        lb = QWidget()
        lb.setLayout(self.list_box)
        sc = QScrollArea(objectName="plain")
        sc.setWidgetResizable(True)
        sc.setWidget(lb)
        sc.setFrameShape(QFrame.NoFrame)
        self.right_l.addWidget(sc, 1)
        body.addWidget(right, 1)
        lay.addLayout(body, 1)

        foot = QFrame(objectName="footer")
        fl = QHBoxLayout(foot)
        fl.setContentsMargins(40, 14, 40, 14)
        self.folder = label("", "caption")
        fl.addWidget(self.folder, 1)
        cancel = QPushButton("Annuleren")
        cancel.clicked.connect(main.show_home)
        self.start = QPushButton("Start met scannen", objectName="primary")
        self.start.setIcon(line_icon("scanner", "white"))
        self.start.clicked.connect(self.create)
        fl.addWidget(cancel)
        fl.addWidget(self.start)
        outer.addWidget(foot)

    # ------------------------------------------------------------ gedrag
    def reset(self):
        for w in (self.artist, self.title, self.year, self.catno, self.discogs):
            w.clear()
        self.fetch_msg.setText("")
        self.packs.buttons()[0].setChecked(True)
        self.on_pack(self.packs.buttons()[0])
        self.disc.setChecked(True)
        self.update_naps()
        self.update_folder()
        self.artist.setFocus()

    def pack_key(self) -> str:
        b = self.packs.checkedButton()
        return b.property("key") if b else "jewel"

    def on_pack(self, _b):
        self.pages.blockSignals(True)
        self.pages.setValue(DEFAULT_PAGES.get(self.pack_key(), 0))
        self.pages.blockSignals(False)
        self.rebuild()

    def rebuild(self):
        while self.list_box.count():
            it = self.list_box.takeAt(0)
            if it.widget():
                w = it.widget()
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self.parts = checklist(self.pack_key(), self.pages.value(), self.disc.isChecked())
        self.checks = []
        for i, p in enumerate(self.parts):
            row = QWidget()
            row.setMinimumHeight(42)
            row.setStyleSheet("border-bottom:1px solid #F0F0F0;")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 0, 0, 0)
            cb = QCheckBox()
            cb.setChecked(True)
            cb.setStyleSheet("border:0;")
            self.checks.append(cb)
            rl.addWidget(cb)
            n = label(f"{i + 1}", "caption")
            n.setFixedWidth(22)
            n.setStyleSheet("border:0;")
            rl.addWidget(n)
            name = label(p.label)
            name.setStyleSheet("border:0;")
            rl.addWidget(name, 1)
            mm = p.expected_mm
            dims = "" if not mm else (f"Ø {mm[0]:.0f} mm" if p.kind == "disc" else f"{mm[0]:.0f} × {mm[1]:.0f} mm")
            d = label(dims, "caption")
            d.setStyleSheet("border:0;")
            rl.addWidget(d)
            self.list_box.addWidget(row)
        self.list_box.addStretch(1)
        self.right_hint.setText(f"Voorstel voor een {PACKAGES[self.pack_key()].lower()}, in deze volgorde. Vink uit "
                                "wat er niet is. Onderdelen toevoegen kan later ook nog, tijdens het scannen.")

    def update_naps(self):
        s = self.main.s
        if not Path(s.naps2_console).is_file():
            self.naps.setObjectName("warnbar")
            self.naps_text.setText("NAPS2 is niet gevonden. Installeer NAPS2 (naps2.com) of stel het pad in bij "
                                   "Standaardacties.")
        elif s.naps2_use_profile and not naps2.profile_exists(s.naps2_profile):
            self.naps.setObjectName("infobar")
            self.naps_text.setText(f"NAPS2 gevonden. Het profiel {s.naps2_profile} bestaat nog niet; de app helpt je "
                                   "het aan te maken bij de eerste scan.")
        else:
            self.naps.setObjectName("okbar")
            prof = s.naps2_profile if s.naps2_use_profile else "vaste instellingen"
            self.naps_text.setText(f"NAPS2 gevonden · profiel {prof} · 600 dpi")
        self.naps.style().unpolish(self.naps)
        self.naps.style().polish(self.naps)

    def release(self) -> Release:
        from cdartwork.discogs_api import parse_id
        return Release(artist=self.artist.text().strip(), title=self.title.text().strip(),
                       year=self.year.text().strip(), catno=self.catno.text().strip(),
                       discogs_id=parse_id(self.discogs.text()), packaging=self.pack_key(),
                       label=getattr(self, "_label", ""))

    def update_folder(self):
        self.folder.setText(f"Map: {Path(self.main.s.archive_root) / self.release().folder_name()}")
        self.start.setEnabled(bool(self.artist.text().strip() and self.title.text().strip()))

    def fetch(self):
        from cdartwork.discogs_api import fetch_release
        self.fetch_msg.setText("Ophalen bij Discogs…")
        self.repaint()
        try:
            r = fetch_release(self.discogs.text())
        except Exception as e:  # noqa: BLE001 - netwerk of ongeldig nummer: melden
            self.fetch_msg.setText(f"Ophalen mislukt: {e}")
            return
        self.artist.setText(r.artist)
        self.title.setText(r.title)
        self.year.setText(r.year)
        self.catno.setText(r.catno)
        self._label = r.label
        self.fetch_msg.setText(f"Opgehaald: {r.display} ({r.year}) · {r.label} {r.catno}".strip())

    def create(self):
        parts = [p for p, cb in zip(self.parts, self.checks) if cb.isChecked()]
        if not parts:
            self.main.toast("Kies minstens één onderdeel om te scannen")
            return
        self.main.create_project(self.release(), parts)


def kinds_menu_items() -> list[tuple[str, str]]:
    """Onderdelen die je tijdens het scannen nog kunt toevoegen."""
    return [(k, KINDS[k][0]) for k in ("booklet_spread", "disc", "spine", "obi", "sticker", "poster", "other")]
