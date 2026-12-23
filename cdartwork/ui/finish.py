"""Afronden: wat er in de vier mappen staat, met een knop om elke map te openen."""
from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from cdartwork.pipeline import folder_summary
from cdartwork.project import ARCH, DISCOGS, FLAC, ORIG
from cdartwork.ui import theme
from cdartwork.ui.home import open_folder
from cdartwork.ui.widgets import card, label, line_icon, load_image

if TYPE_CHECKING:
    from cdartwork.ui.main_window import MainWindow


def _size(n: int) -> str:
    if n >= 1_000_000_000:
        return f"{n / 1e9:.1f} GB".replace(".", ",")
    if n >= 1_000_000:
        return f"{n / 1e6:.1f} MB".replace(".", ",")
    return f"{n / 1e3:.0f} kB"


class FinishPage(QWidget):
    def __init__(self, main: "MainWindow"):
        super().__init__()
        self.main = main
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        layer = QWidget(objectName="layer")
        outer.addWidget(layer, 1)
        lay = QVBoxLayout(layer)
        lay.setContentsMargins(40, 28, 40, 20)
        lay.setSpacing(20)
        head = QHBoxLayout()
        head.setSpacing(16)
        self.icon = QLabel()
        self.icon.setFixedSize(48, 48)
        self.icon.setAlignment(Qt.AlignCenter)
        head.addWidget(self.icon)
        col = QVBoxLayout()
        col.setSpacing(2)
        self.title = label("", "title")
        self.sub = label("", "muted", wrap=True)
        col.addWidget(self.title)
        col.addWidget(self.sub)
        head.addLayout(col, 1)
        openp = QPushButton("  Projectmap openen")
        openp.setIcon(line_icon("folder"))
        openp.clicked.connect(lambda: self.main.prj and open_folder(self.main.prj.folder))
        head.addWidget(openp, 0, Qt.AlignTop)
        lay.addLayout(head)

        grid = QGridLayout()
        grid.setSpacing(16)
        self.cards = {}
        specs = {
            ORIG: ("1", "Originelen", "Precies wat de scanner gaf: TIFF, 600 dpi. Alleen-lezen, met controlegetal (SHA-256)."),
            ARCH: ("2", "Archief", "Rechtgezet, bijgesneden en verbeterd. TIFF (LZW, zonder verlies), 600 dpi, kleurprofiel ingebed."),
            FLAC: ("3", "FLAC-tags", ""),
            DISCOGS: ("4", "Discogs", ""),
        }
        for i, (folder, (n, name, spec)) in enumerate(specs.items()):
            c, cl = card((20, 16, 20, 16), 10)
            top = QHBoxLayout()
            num = QLabel(n)
            num.setFixedSize(28, 28)
            num.setAlignment(Qt.AlignCenter)
            num.setStyleSheet(f"background:{theme.BRAND_BG};color:{theme.BRAND_FG};border-radius:4px;font-weight:600;")
            top.addWidget(num)
            tc = QVBoxLayout()
            tc.setSpacing(0)
            t = label(name)
            t.setStyleSheet("font-size:12pt;font-weight:600;")
            tc.addWidget(t)
            tc.addWidget(label(folder, "caption"))
            top.addLayout(tc, 1)
            ob = QPushButton("Map openen", objectName="link")
            ob.clicked.connect(lambda _c=False, f=folder: self.main.prj and open_folder(self.main.prj.folder / f))
            top.addWidget(ob)
            cl.addLayout(top)
            sp = label(spec, wrap=True)
            sp.setStyleSheet(f"color:{theme.INK2};")
            cl.addWidget(sp)
            row = QHBoxLayout()
            row.setSpacing(6)
            thumbs = QHBoxLayout()
            thumbs.setSpacing(6)
            row.addLayout(thumbs)
            row.addStretch(1)
            total = label("", "caption")
            row.addWidget(total)
            cl.addLayout(row)
            self.cards[folder] = (sp, thumbs, total)
            grid.addWidget(c, i // 2, i % 2)
        lay.addLayout(grid)
        self.info = QFrame(objectName="infobar")
        il = QHBoxLayout(self.info)
        il.setContentsMargins(14, 10, 14, 10)
        il.addWidget(label("Dit project blijft in de lijst. Je kunt het later openen om iets bij te scannen, of "
                           "opnieuw laten verwerken als de standaardacties veranderen: de originelen in map 1 "
                           "worden nooit aangepast.", wrap=True), 1)
        lay.addWidget(self.info)
        lay.addStretch(1)

        foot = QFrame(objectName="footer")
        fl = QHBoxLayout(foot)
        fl.setContentsMargins(40, 14, 40, 14)
        parts = QPushButton("Onderdelen bekijken")
        parts.clicked.connect(lambda: self.main.show_scan())
        fl.addWidget(parts)
        fl.addStretch(1)
        home = QPushButton("Naar projecten")
        home.clicked.connect(main.show_home)
        nxt = QPushButton("Volgende cd", objectName="primary")
        nxt.clicked.connect(main.new_project)
        fl.addWidget(home)
        fl.addWidget(nxt)
        outer.addWidget(foot)

    def refresh(self):
        prj = self.main.prj
        if not prj:
            return
        s = self.main.s
        ok, _done, total = prj.counts()
        name = prj.release.title or "Dit project"
        if prj.finished:
            self.title.setText(f"{name} is klaar")
            self.sub.setText(f"{total} onderdelen gescand en goedgekeurd. Alles staat in {prj.folder}")
            self.icon.setPixmap(line_icon("check", theme.OK, 24).pixmap(24, 24))
            self.icon.setStyleSheet(f"background:{theme.OK_BG};border-radius:24px;")
        else:
            self.title.setText(name)
            self.sub.setText(f"{ok} van {total} onderdelen goedgekeurd. Alles staat in {prj.folder}")
            self.icon.setPixmap(line_icon("scanner", theme.WARN, 24).pixmap(24, 24))
            self.icon.setStyleSheet(f"background:{theme.WARN_BG};border-radius:24px;")
        self.cards[FLAC][0].setText(f"JPEG, sRGB, lange zijde {s.flac_long_side} px, kwaliteit {s.flac_quality}, max. "
                                    f"{s.flac_max_bytes / 1e6:.0f} MB. cover.jpg is de voorkant, back.jpg de "
                                    "achterkant, klaar om in te sluiten.")
        self.cards[DISCOGS][0].setText(f"JPEG, sRGB, lange zijde {s.discogs_long_side} px, max. "
                                       f"{s.discogs_max_bytes / 1e6:.0f} MB per bestand, genummerd in de volgorde "
                                       "die Discogs aanhoudt.")
        for folder, (_sp, thumbs, total) in self.cards.items():
            while thumbs.count():
                it = thumbs.takeAt(0)
                if it.widget():
                    it.widget().deleteLater()
            pattern = "*.tif" if folder in (ORIG, ARCH) else "*.jpg"
            n, size = folder_summary(prj.folder / folder, pattern)
            total.setText(f"{n} bestand{'' if n == 1 else 'en'} · {_size(size)}")
            # elke kaart toont de bestanden uit zijn eigen map, dus bij het archief de volledige scan
            for f in sorted((prj.folder / folder).glob(pattern))[:7]:
                pm = self._thumb(f)
                if pm is None:
                    continue
                th = QLabel()
                th.setPixmap(pm)
                th.setToolTip(f.name)
                thumbs.addWidget(th)

    def _thumb(self, f) -> QPixmap | None:
        """Miniatuur van 40 px hoog; TIFF's van 600 dpi zijn traag te laden, dus onthouden per bestand en wijzigdatum."""
        try:
            key = (str(f), f.stat().st_mtime)
        except OSError:
            return None
        cache = self.__dict__.setdefault("_thumbs", {})
        if key not in cache:
            img = load_image(f, 400)
            cache[key] = None if img is None else QPixmap.fromImage(img).scaledToHeight(40, Qt.SmoothTransformation)
        return cache[key]
