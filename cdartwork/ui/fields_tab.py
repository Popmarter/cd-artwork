"""Tabblad 2: de Discogs-identificatievelden die uit de inlay, rug, sticker of booklet gelezen zijn."""
from __future__ import annotations

import os
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QCheckBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout,
                               QWidget)

from cdartwork import inlay
from cdartwork.export import read_ocr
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
        self.edits: dict[str, QLineEdit] = {}
        self.save_timer = QTimer(self, singleShot=True, interval=700)
        self.save_timer.timeout.connect(self.store_edits)

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---- links: scan-pagina's doorbladeren
        side = QWidget(objectName="side")
        side.setFixedWidth(640)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(14, 14, 14, 14)
        sl.setSpacing(10)
        sl.addWidget(QLabel("Gescande pagina's", objectName="h1"))
        hint = QLabel("Blader door alle gescande onderdelen (inlay, rug, sticker, booklet) op zoek naar codes. "
                      "Selecteer een pagina en klik op Lees tekst om de Discogs-velden ermee te (laten) vullen. "
                      "Klik bij een veld op Bron om direct naar de juiste pagina en plek te springen.")
        hint.setWordWrap(True)
        hint.setProperty("muted", True)
        sl.addWidget(hint)
        self.src_list = QListWidget()
        self.src_list.setMaximumHeight(140)
        self.src_list.currentRowChanged.connect(lambda _r: self._on_source_selected())
        sl.addWidget(self.src_list)
        self.read_btn = QPushButton("Lees tekst")
        self.read_btn.setToolTip("Leest de geselecteerde pagina met OCR en vult de Discogs-velden ermee")
        self.read_btn.clicked.connect(self.read_selected)
        sl.addWidget(self.read_btn)
        self.raw_text = QPlainTextEdit(readOnly=True)
        self.raw_text.setMaximumHeight(90)
        self.raw_text.setPlaceholderText("Nog geen tekst gelezen voor deze pagina.")
        self.raw_text.setStyleSheet("color:#9097a3;font-family:Consolas,monospace;font-size:8pt;"
                                    "background:#11161f;border:1px solid #232c3d;")
        self.raw_text.setToolTip("De ruwe, door OCR gelezen tekst van deze pagina — zo kun je zien of er iets "
                                 "gelezen is, ook als geen enkel Discogs-veld een match vond.")
        sl.addWidget(self.raw_text)
        self.view = ImageView()
        self.view.setMinimumHeight(440)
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
    def _current_source_id(self) -> str | None:
        it = self.src_list.currentItem()
        return it.data(Qt.UserRole) if it else None

    def refresh(self, keep: str | None = None):
        if self.save_timer.isActive():
            self.save_timer.stop()
            self.store_edits()
        prj = self.prj
        keep = keep if keep is not None else self._current_source_id()
        self.src_list.blockSignals(True)
        self.src_list.clear()
        srcs = inlay.sources(prj) if prj else []
        sel = 0
        for i, p in enumerate(srcs):
            st = prj.state(p)
            ok = st.ocr_status == "read"
            it = QListWidgetItem(f"{'✓' if ok else '…'}  {p.label}" + ("" if ok else "  · tekst nog niet gelezen"))
            it.setData(Qt.UserRole, p.id)
            self.src_list.addItem(it)
            if p.id == keep:
                sel = i
        self.src_list.blockSignals(False)
        if srcs:
            self.src_list.setCurrentRow(sel)
        self.show_source()
        self._update_read_btn()
        self._update_raw_text()

        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(24, 20, 24, 24)
        lay.setSpacing(14)
        title = QLabel("Discogs-velden", objectName="h1")
        title.setStyleSheet("font-size: 15pt;")
        lay.addWidget(title)
        self.edits = {}
        if not srcs:
            msg = QLabel("Nog geen bron. Scan de inlay, rug, sticker of booklet in tabblad 1. Selecteer hier een "
                         "pagina en klik op Lees tekst: de app zet de gelezen codes dan bij het juiste Discogs-veld.")
            msg.setWordWrap(True)
            msg.setProperty("muted", True)
            lay.addWidget(msg)
            lay.addStretch(1)
            self.scroll.setWidget(content)
            self.fields = []
            self._update_side()
            return
        intro = QLabel("De app zet elke gevonden code bij het Discogs-veld waar hij hoort; niets komt van Discogs. "
                       "Klopt iets niet, typ het dan in het vak. Lege vakken komen niet in de txt. "
                       "Velden met <span style='" + KEY_STYLE + "'>sleutel</span> onderscheiden varianten van "
                       "deze release.")
        intro.setTextFormat(Qt.RichText)
        intro.setWordWrap(True)
        intro.setProperty("muted", True)
        lay.addWidget(intro)

        es_box = QCheckBox("Spaanse persing (toont Depósito Legal)")
        es_box.setChecked(bool(prj.release.es_pressing))
        es_box.toggled.connect(self.toggle_es_pressing)
        lay.addWidget(es_box)

        self.fields = inlay.current(prj)
        box = QFrame(objectName="card")
        g = QGridLayout(box)
        g.setContentsMargins(12, 10, 12, 10)
        g.setHorizontalSpacing(12)
        g.setVerticalSpacing(6)
        r = 0
        for f in self.fields:
            if f.name == "Depósito Legal" and not prj.release.es_pressing:
                continue
            self._field_row(g, r, f)
            r += 1
        g.setColumnStretch(1, 3)
        g.setColumnStretch(2, 2)
        lay.addWidget(box)
        lay.addStretch(1)
        self.scroll.setWidget(content)
        self._update_side()

    def toggle_es_pressing(self, checked: bool):
        prj = self.prj
        if not prj or prj.release.es_pressing == checked:
            return
        self._collect()
        prj.release.es_pressing = checked
        prj.save()
        self.refresh()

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
            self.view.set_image(None, "Geen pagina gescand")
            return
        img = load_image(prj.archive(p))
        self.view.set_image(img, "" if img else "Scan wordt verwerkt…")
        self.view.set_boxes([(bbox, HL)] if bbox else [])

    def _on_source_selected(self):
        self.show_source()
        self._update_read_btn()
        self._update_raw_text()

    # ------------------------------------------------------------ tekst lezen
    def _update_read_btn(self):
        prj = self.prj
        pid = self._current_source_id()
        busy = bool(prj and pid and self.main.is_pending(pid))
        self.read_btn.setEnabled(bool(prj and pid) and not busy)
        self.read_btn.setText("Tekst wordt gelezen…" if busy else "Lees tekst")

    def _update_raw_text(self):
        prj = self.prj
        pid = self._current_source_id()
        part = prj.part_by_id(pid) if prj and pid else None
        data = read_ocr(prj.ocr_file(part)) if part else None
        self.raw_text.setPlainText((data or {}).get("text", "") if data else "")

    def read_selected(self):
        prj = self.prj
        pid = self._current_source_id()
        part = prj.part_by_id(pid) if prj and pid else None
        if not part:
            return
        if self.main.is_pending(pid):
            self.main.toast("Deze pagina wordt al gelezen")
            return
        self.main.enqueue_ocr(part)
        self._update_read_btn()
        self.main.toast(f"Tekst lezen: {part.label}…")

    def on_ocr_done(self, pid: str):
        self.refresh(keep=self._current_source_id())

    # ------------------------------------------------------------ bewaren
    def _visible_fields(self) -> list[inlay.Field]:
        prj = self.prj
        return [f for f in self.fields if f.name != "Depósito Legal" or (prj and prj.release.es_pressing)]

    def _collect(self):
        for f in self.fields:
            e = self.edits.get(f.id)
            if e is not None:
                f.value = e.text().strip()

    def store_edits(self):
        """Aanpassingen bewaren (nog geen txt): ze blijven staan als je de release later opent."""
        if not self.prj or not self.fields:
            return
        self._collect()
        old = inlay.load_edits(self.prj)
        old["fields"] = {f.id: f.value for f in self.fields}
        inlay.save_edits(self.prj, old)
        self._update_side()

    def save(self):
        if not self.prj or not self.fields:
            return
        self.save_timer.stop()
        self._collect()
        try:
            out = inlay.write_fields(self.prj, self._visible_fields())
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
        fields = self._visible_fields()
        vals = [(self.edits[f.id].text().strip() if f.id in self.edits else f.value) for f in fields]
        filled = sum(1 for v in vals if v)
        keys = sum(1 for f, v in zip(fields, vals) if f.key and v)
        return filled, len(fields), keys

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
