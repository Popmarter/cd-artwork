"""Nieuw project: release, verpakking en de lijst onderdelen die gescand gaan worden."""
from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QFrame, QHBoxLayout, QLineEdit, QListWidget,
                               QListWidgetItem, QPushButton, QScrollArea, QVBoxLayout, QWidget)

from cdartwork import discogs_api, naps2
from cdartwork.parts import DEFAULT_PAGES, KINDS, PACKAGES, Part, checklist
from cdartwork.project import Release
from cdartwork.ui.dialogs import DiscogsDialog
from cdartwork.ui.widgets import card, label, line_icon

if TYPE_CHECKING:
    from cdartwork.ui.main_window import MainWindow


MAX_ROWS = 200  # zoveel cd's tegelijk in de lijst; verder zoek je
SYNC_AFTER = 15 * 60  # s; is de bewaarde lijst ouder, dan wordt hij bij het openen bijgewerkt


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
        self.coll = discogs_api.Collection()
        self.syncing: tuple | None = None  # (token, gebruiker, map) die nu wordt opgehaald
        self.sync_error = ""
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
        head = QHBoxLayout()
        head.addWidget(label("Cd uit je Discogs-collectie", "h2"), 1)
        self.sync_b = QPushButton("Bijwerken", objectName="link")
        self.sync_b.setToolTip("Je collectie opnieuw ophalen bij Discogs, bijvoorbeeld na het toevoegen van een cd")
        self.sync_b.clicked.connect(self.sync)
        self.folder_b = QPushButton("Map wijzigen", objectName="link")
        self.folder_b.clicked.connect(self.link_discogs)
        head.addWidget(self.sync_b)
        head.addWidget(self.folder_b)
        rl.addLayout(head)
        self.link_box = QFrame(objectName="infobar")
        ll = QHBoxLayout(self.link_box)
        ll.setContentsMargins(12, 10, 12, 10)
        ll.addWidget(label("Je scant alleen cd's die in je Discogs-collectie staan. Koppel eerst je collectie met je "
                           "token en kies de map.", wrap=True), 1)
        link = QPushButton("Koppelen…", objectName="primary")
        link.clicked.connect(self.link_discogs)
        ll.addWidget(link)
        rl.addWidget(self.link_box)
        self.search = QLineEdit(placeholderText="Zoek op artiest, titel, catalogusnummer of releasenummer")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.fill)
        rl.addWidget(self.search)
        self.results = QListWidget()
        self.results.setMinimumHeight(100)
        self.results.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.results.currentItemChanged.connect(lambda *_: self.on_item())
        rl.addWidget(self.results, 1)
        self.coll_msg = label("", "caption", wrap=True)
        rl.addWidget(self.coll_msg)
        self.filler = QWidget()  # houdt kop en melding bovenaan zolang er geen lijst is
        rl.addWidget(self.filler, 1)
        left.addWidget(rel, 1)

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
        self.packs.buttonClicked.connect(self.on_pack_clicked)
        pl.addLayout(prow)
        self.pack_why = label("", "caption", wrap=True)
        pl.addWidget(self.pack_why)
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
        lw = QWidget()
        lw.setLayout(left)
        lw.setFixedWidth(570)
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
        self._auto_for = None
        self.pack_why.setText("")
        self.packs.buttons()[0].setChecked(True)
        self.on_pack(self.packs.buttons()[0])
        self.disc.setChecked(True)
        self.update_naps()
        self.results.setCurrentItem(None)
        self.search.clear()
        self.collection_changed()
        self.search.setFocus()

    # ------------------------------------------------------------ collectie
    def collection_changed(self):
        """Bij het openen en na het koppelen: de bewaarde lijst tonen en zo nodig bijwerken."""
        self.coll = discogs_api.load_cache(self.main.s)
        self.sync_error = ""
        self.fill()
        if self.main.s.discogs_ready and self.coll.age_seconds > SYNC_AFTER:
            self.sync()

    def link_discogs(self):
        if DiscogsDialog(self.main.s, self).exec():
            self.collection_changed()

    def _wanted(self) -> tuple:
        s = self.main.s
        return s.discogs_token, s.discogs_user, s.discogs_folder

    def sync(self):
        want = self._wanted()
        if not self.main.s.discogs_ready or self.syncing == want:
            return
        self.syncing, self.sync_error = want, ""
        self.main.net.submit("collection", f"{want[1]}/{want[2]}", lambda: discogs_api.sync(*want))
        self.update_collection()

    def on_synced(self, key: str, coll, err: str):
        want = self._wanted()
        if key != f"{want[1]}/{want[2]}":
            return  # intussen is een andere map gekozen; die is al onderweg
        self.syncing, self.sync_error = None, err
        if coll is not None:
            self.coll = coll
        self.fill()

    def selected(self) -> discogs_api.Item | None:
        it = self.results.currentItem()
        return it.data(Qt.UserRole) if it else None

    def fill(self):
        keep = self.selected()
        found = self.coll.search(self.search.text())
        self.results.blockSignals(True)
        self.results.clear()
        self.results.setCurrentItem(None)
        for item in found[:MAX_ROWS]:
            row = QListWidgetItem()
            row.setData(Qt.UserRole, item)
            row.setToolTip(f"{item.artist} – {item.title}\n{item.details}\nDiscogs r{item.id}")
            row.setSizeHint(QSize(100, 50))
            self.results.addItem(row)
            w = QWidget()
            wl = QVBoxLayout(w)
            wl.setContentsMargins(10, 5, 10, 5)
            wl.setSpacing(0)
            for text, kind in ((f"{item.artist} – {item.title}", ""), (item.details, "caption")):
                lb = label(text, kind)
                lb.setTextFormat(Qt.PlainText)
                lb.setMinimumWidth(1)  # lange titels afkappen in plaats van de lijst oprekken
                wl.addWidget(lb)
            self.results.setItemWidget(row, w)
            if keep and item.id == keep.id:
                self.results.setCurrentItem(row)
        self.results.blockSignals(False)
        self.found = len(found)
        self.update_collection()
        self.update_folder()

    def update_collection(self):
        s = self.main.s
        ready = s.discogs_ready
        self.link_box.setVisible(not ready)
        self.filler.setVisible(not ready)
        for w in (self.sync_b, self.folder_b, self.search, self.results, self.coll_msg):
            w.setVisible(ready)
        self.sync_b.setEnabled(self.syncing is None)
        n = len(self.coll.items)
        lines = []
        if self.sync_error:
            lines.append(self.sync_error + (" Je ziet de lijst van de vorige keer." if n else ""))
        elif self.syncing:
            lines.append("Collectie wordt opgehaald bij Discogs…")
        if n or not (self.syncing or self.sync_error):
            text = f"Map {s.discogs_folder_name}: {n} cd{'' if n == 1 else chr(39) + 's'}"
            if self.coll.skipped:
                text += f" ({self.coll.skipped} andere dragers niet getoond)"
            if self.search.text().strip():
                text += f" · {self.found} gevonden"
            if self.found > MAX_ROWS:
                text += f" · de eerste {MAX_ROWS} getoond, zoek om de rest te zien"
            if self.search.text().strip() and not self.found and not self.syncing:
                text += ". Net toegevoegd aan je collectie? Klik op Bijwerken."
            lines.append(text)
        self.coll_msg.setText("\n".join(lines))

    def pack_key(self) -> str:
        b = self.packs.checkedButton()
        return b.property("key") if b else "jewel"

    def on_item(self):
        """Een cd gekozen: de verpakking volgt uit de formaatomschrijving op Discogs (één klik minder)."""
        item = self.selected()
        if item and item.id != getattr(self, "_auto_for", None):
            self._auto_for = item.id
            key, why = discogs_api.guess_packaging(item.format)
            for b in self.packs.buttons():
                if b.property("key") == key:
                    b.setChecked(True)
                    self.on_pack(b)
            self.pack_why.setText(f"Automatisch gekozen: {why}. Klopt het niet, klik dan op de juiste verpakking.")
        elif not item:
            self._auto_for = None
            self.pack_why.setText("")
        self.update_folder()

    def on_pack_clicked(self, b):
        self.pack_why.setText("Zelf gekozen." if self.selected() else "")
        self.on_pack(b)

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

    def release(self) -> Release | None:
        item = self.selected()
        return item.release(self.pack_key()) if item else None

    def update_folder(self):
        rel = self.release()
        self.folder.setText(f"Map: {Path(self.main.s.archive_root) / rel.folder_name()}" if rel
                            else "Kies een cd uit je collectie om te beginnen.")
        self.start.setEnabled(rel is not None)

    def create(self):
        rel = self.release()
        if rel is None:
            return
        parts = [p for p, cb in zip(self.parts, self.checks) if cb.isChecked()]
        if not parts:
            self.main.toast("Kies minstens één onderdeel om te scannen")
            return
        self.main.create_project(rel, parts)


def kinds_menu_items() -> list[tuple[str, str]]:
    """Onderdelen die je tijdens het scannen nog kunt toevoegen."""
    return [(k, KINDS[k][0]) for k in ("booklet_spread", "disc", "spine", "obi", "sticker", "poster", "other")]
