"""Tabblad 3: de Discogs-velden die uit de inlay-achterkant en ruggen gelezen zijn."""
from __future__ import annotations

import os
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

from cdartwork import inlay
from cdartwork.ui.widgets import ImageView, load_image

if TYPE_CHECKING:
    from cdartwork.ui.main_window import MainWindow

HL = "#ff4b2b"
KEY_STYLE = "background:#1b2740;color:#8fb6ff;border-radius:9px;padding:2px 8px;font-weight:600;"


class FieldsTab(QWidget):
    def __init__(self, main: "MainWindow"):
        super().__init__()
        self.main = main
        self.fields: list[inlay.Field] = []
        self.tracks: list[inlay.Track] = []
        self.edits: dict[str, QLineEdit] = {}
        self.track_rows: list[tuple[QLineEdit, QLineEdit, QLineEdit, inlay.Track]] = []
        self.save_timer = QTimer(self, singleShot=True, interval=700)
        self.save_timer.timeout.connect(self.store_edits)

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---- links: bronnen en scan
        side = QWidget(objectName="side")
        side.setFixedWidth(460)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(14, 14, 14, 14)
        sl.setSpacing(10)
        sl.addWidget(QLabel("Bronnen", objectName="h1"))
        hint = QLabel("Inlay-achterkant (met ruggen) en los gescande ruggen. Een losse rug voeg je toe in tabblad 1 "
                      "via Onderdeel toevoegen → Rug. Klik bij een veld op Bron om te zien waar het staat.")
        hint.setWordWrap(True)
        hint.setProperty("muted", True)
        sl.addWidget(hint)
        self.src_list = QListWidget()
        self.src_list.setMaximumHeight(96)
        self.src_list.currentRowChanged.connect(lambda _r: self.show_source())
        sl.addWidget(self.src_list)
        self.view = ImageView()
        self.view.setMinimumHeight(260)
        sl.addWidget(self.view, 1)
        self.summary = QLabel("")
        self.summary.setWordWrap(True)
        self.summary.setTextFormat(Qt.RichText)
        sl.addWidget(self.summary)
        self.save_btn = QPushButton("Opslaan als txt   Ctrl+S", objectName="primary")
        self.save_btn.clicked.connect(self.save)
        sl.addWidget(self.save_btn)
        row = QHBoxLayout()
        self.open_inlay = QPushButton("Inlay-tekst openen")
        self.open_inlay.clicked.connect(lambda: self._open(inlay.inlay_txt_path(self.prj)))
        self.open_fields = QPushButton("Velden-txt openen")
        self.open_fields.clicked.connect(lambda: self._open(inlay.fields_txt_path(self.prj)))
        row.addWidget(self.open_inlay)
        row.addWidget(self.open_fields)
        sl.addLayout(row)
        self.variant_btn = QPushButton("Variant zoeken op Discogs · volgende fase")
        self.variant_btn.setEnabled(False)
        sl.addWidget(self.variant_btn)
        root.addWidget(side)

        # ---- rechts: de velden
        right = QWidget(objectName="stage")
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        rl.addWidget(self.scroll)
        root.addWidget(right, 1)

        sc = QShortcut(QKeySequence("Ctrl+S"), self)
        sc.setContext(Qt.WidgetWithChildrenShortcut)
        sc.activated.connect(self.save)

    @property
    def prj(self):
        return self.main.prj

    # ------------------------------------------------------------ opbouwen
    def refresh(self):
        if self.save_timer.isActive():
            self.save_timer.stop()
            self.store_edits()
        prj = self.prj
        self.src_list.blockSignals(True)
        self.src_list.clear()
        srcs = inlay.sources(prj) if prj else []
        for p in srcs:
            st = prj.state(p)
            ok = st.ocr_status == "approved"
            it = QListWidgetItem(f"{'✓' if ok else '…'}  {p.label}" + ("" if ok else "  · tekst nog niet goedgekeurd"))
            it.setData(Qt.UserRole, p.id)
            self.src_list.addItem(it)
        self.src_list.blockSignals(False)
        if srcs:
            self.src_list.setCurrentRow(0)
        self.show_source()

        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(24, 20, 24, 24)
        lay.setSpacing(14)
        title = QLabel("Discogs-velden uit de inlay", objectName="h1")
        title.setStyleSheet("font-size: 15pt;")
        lay.addWidget(title)
        self.edits, self.track_rows = {}, []
        if not srcs:
            msg = QLabel("Nog geen bron. Scan de inlay-achterkant (of een losse rug) in tabblad 1 en keur de tekst "
                         "goed in tabblad 2. Daarna zet de app hier de gelezen gegevens bij de juiste Discogs-velden.")
            msg.setWordWrap(True)
            msg.setProperty("muted", True)
            lay.addWidget(msg)
            lay.addStretch(1)
            self.scroll.setWidget(content)
            self.fields, self.tracks = [], []
            self._update_side()
            return
        intro = QLabel("De app zet elke gelezen waarde bij het Discogs-veld waar hij hoort; niets komt van Discogs. "
                       "Klopt iets niet, typ het dan in het vak. Lege vakken komen niet in de txt. "
                       "Velden met <span style='" + KEY_STYLE + "'>sleutel</span> onderscheiden varianten en zijn "
                       "straks de basis om de juiste release op Discogs te vinden.")
        intro.setTextFormat(Qt.RichText)
        intro.setWordWrap(True)
        intro.setProperty("muted", True)
        lay.addWidget(intro)
        if not inlay.inlay_ready(prj):
            warn = QLabel("! Nog niet alle bronnen zijn goedgekeurd in tabblad 2: de velden kunnen nog veranderen.")
            warn.setStyleSheet("color:#f0a400;")
            lay.addWidget(warn)

        self.fields, self.tracks = inlay.current(prj)
        for grp in inlay.GROUPS:
            h = QLabel(grp)
            h.setStyleSheet("font-weight:700; font-size:11pt; margin-top:8px;")
            lay.addWidget(h)
            box = QFrame(objectName="card")
            g = QGridLayout(box)
            g.setContentsMargins(12, 10, 12, 10)
            g.setHorizontalSpacing(12)
            g.setVerticalSpacing(6)
            if grp == "Tracklist":
                self._tracks_grid(g)
            else:
                for r, f in enumerate(x for x in self.fields if x.group == grp):
                    self._field_row(g, r, f)
            g.setColumnStretch(1, 3)
            g.setColumnStretch(2, 2)
            lay.addWidget(box)
        lay.addStretch(1)
        self.scroll.setWidget(content)
        self._update_side()

    def _bron(self, part: str, bbox: list[float]) -> QPushButton | QLabel:
        if not part or not bbox:
            return QLabel("")
        b = QPushButton("Bron")
        b.setToolTip("Laat zien waar dit op de scan staat")
        b.clicked.connect(lambda: self.show_source(part, bbox))
        return b

    def _field_row(self, g: QGridLayout, r: int, f: inlay.Field):
        name = QLabel(f.name)
        name.setStyleSheet("font-weight:600;")
        g.addWidget(name, r, 0)
        e = QLineEdit(f.value)
        e.setPlaceholderText("niet gevonden")
        e.setAccessibleName(f.name)
        e.textEdited.connect(lambda _t: self.save_timer.start())
        self.edits[f.id] = e
        g.addWidget(e, r, 1)
        how = QLabel(("aangepast · " if f.edited else "") + f.how)
        how.setProperty("muted", True)
        how.setWordWrap(True)
        g.addWidget(how, r, 2)
        g.addWidget(self._bron(f.part, f.bbox), r, 3)
        if f.key:
            k = QLabel("sleutel")
            k.setStyleSheet(KEY_STYLE)
            k.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
            g.addWidget(k, r, 4)

    def _tracks_grid(self, g: QGridLayout):
        for c, t in enumerate(("Position", "Title", "Duration")):
            lab = QLabel(t)
            lab.setProperty("muted", True)
            g.addWidget(lab, 0, c)
        if not self.tracks:
            none = QLabel("Geen tracklist gevonden (regels als „1 Titel 3:42”).")
            none.setProperty("muted", True)
            g.addWidget(none, 1, 0, 1, 4)
        for r, t in enumerate(self.tracks, start=1):
            pos, ttl, dur = QLineEdit(t.position), QLineEdit(t.title), QLineEdit(t.duration)
            pos.setMaximumWidth(70)
            dur.setMaximumWidth(90)
            for w, n in ((pos, "Positie"), (ttl, "Titel"), (dur, "Duur")):
                w.setAccessibleName(f"{n} track {t.position}")
                w.textEdited.connect(lambda _t: self.save_timer.start())
            g.addWidget(pos, r, 0)
            g.addWidget(ttl, r, 1)
            g.addWidget(dur, r, 2)
            g.addWidget(self._bron(t.part, t.bbox), r, 3)
            self.track_rows.append((pos, ttl, dur, t))
        add = QPushButton("+ Track")
        add.clicked.connect(self.add_track)
        g.addWidget(add, len(self.tracks) + 1, 0)

    # ------------------------------------------------------------ bron tonen
    def show_source(self, part: str | None = None, bbox: list[float] | None = None):
        prj = self.prj
        if part:
            for i in range(self.src_list.count()):
                if self.src_list.item(i).data(Qt.UserRole) == part:
                    self.src_list.blockSignals(True)
                    self.src_list.setCurrentRow(i)
                    self.src_list.blockSignals(False)
        it = self.src_list.currentItem()
        p = prj.part_by_id(it.data(Qt.UserRole)) if prj and it else None
        if not p:
            self.view.set_image(None, "Geen inlay of rug gescand")
            return
        img = load_image(prj.archive(p))
        self.view.set_image(img, "" if img else "Scan wordt verwerkt…")
        self.view.set_boxes([(bbox, HL)] if bbox else [])

    # ------------------------------------------------------------ bewaren
    def _collect(self):
        for f in self.fields:
            e = self.edits.get(f.id)
            if e is not None:
                f.value = e.text().strip()
        tracks = []
        for pos, ttl, dur, t in self.track_rows:
            tracks.append(inlay.Track(pos.text().strip(), ttl.text().strip(), dur.text().strip(), t.part, t.bbox))
        self.tracks = [t for t in tracks if t.position or t.title or t.duration]

    def store_edits(self):
        """Aanpassingen bewaren (nog geen txt): ze blijven staan als je de release later opent."""
        if not self.prj or not self.fields:
            return
        self._collect()
        old = inlay.load_edits(self.prj)
        old["fields"] = {f.id: f.value for f in self.fields}
        old["tracks"] = [t.__dict__ for t in self.tracks]
        inlay.save_edits(self.prj, old)
        self._update_side()

    def add_track(self):
        self.store_edits()
        n = max([int(t.position) for t in self.tracks if t.position.isdigit()] or [0]) + 1
        self.tracks.append(inlay.Track(str(n), "", ""))
        ed = inlay.load_edits(self.prj)
        ed["fields"] = {f.id: f.value for f in self.fields}
        ed["tracks"] = [t.__dict__ for t in self.tracks]
        inlay.save_edits(self.prj, ed)
        self.refresh()

    def save(self):
        if not self.prj or not self.fields:
            return
        self.save_timer.stop()
        self._collect()
        try:
            out = inlay.write_fields(self.prj, self.fields, self.tracks)
            if inlay.inlay_ready(self.prj):
                inlay.write_inlay_text(self.prj)
        except OSError as e:
            self.main.toast(f"Opslaan mislukt: {e}")
            return
        self.main.toast(f"{out.name} opgeslagen in Tekst", "Map openen", lambda: os.startfile(out.parent))
        self._update_side()

    def _open(self, path):
        if path and path.exists():
            os.startfile(path)
        else:
            self.main.toast("Dit bestand is er nog niet")

    # ------------------------------------------------------------ status
    def counts(self) -> tuple[int, int, int]:
        vals = [(self.edits[f.id].text().strip() if f.id in self.edits else f.value) for f in self.fields]
        filled = sum(1 for v in vals if v)
        keys = sum(1 for f, v in zip(self.fields, vals) if f.key and v)
        return filled, len(self.fields), keys

    def _update_side(self):
        prj = self.prj
        has = bool(prj and self.fields)
        self.save_btn.setEnabled(has)
        self.open_inlay.setEnabled(bool(prj) and inlay.inlay_txt_path(prj).exists())
        self.open_fields.setEnabled(bool(prj) and inlay.fields_txt_path(prj).exists())
        if not has:
            self.summary.setText("")
        else:
            filled, total, keys = self.counts()
            muted = "color:#9097a3"
            self.summary.setText(
                f"<table width='100%'>"
                f"<tr><td style='{muted}'>Velden gevuld</td><td align='right'>{filled} van {total}</td></tr>"
                f"<tr><td style='{muted}'>Tracklist</td><td align='right'>{len(self.tracks)} nummers</td></tr>"
                f"<tr><td style='{muted}'>Zoeksleutels gevuld</td><td align='right'>{keys}</td></tr></table>")
        self.main.update_status()

    def status_text(self) -> str:
        prj = self.prj
        if not prj or not self.fields:
            return "Discogs-velden: nog geen bron"
        filled, total, keys = self.counts()
        saved = inlay.fields_txt_path(prj)
        return (f"Velden gevuld: {filled} van {total}   ·   Zoeksleutels: {keys}   ·   "
                f"{saved.name + ' ✓' if saved.exists() else 'nog niet opgeslagen'}")
