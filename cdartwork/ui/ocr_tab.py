"""Deel 2: gelezen tekst controleren, twijfelwoorden herstellen en scans goedkeuren."""
from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QKeySequence, QShortcut, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QSplitter,
                               QTextEdit, QVBoxLayout, QWidget)

from cdartwork import ocr
from cdartwork.export import read_ocr
from cdartwork.project import now
from cdartwork.ui import theme
from cdartwork.ui.widgets import ImageView, load_image

if TYPE_CHECKING:
    from cdartwork.ui.main_window import MainWindow


class DoubtEdit(QPlainTextEdit):
    next_requested = Signal()
    approve_requested = Signal()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Tab:
            self.next_requested.emit()
            return
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and e.modifiers() & Qt.ControlModifier:
            self.approve_requested.emit()
            return
        super().keyPressEvent(e)


class Doubt:
    def __init__(self, cursor: QTextCursor, data: dict):
        self.cursor = cursor
        self.data = data
        self.resolved = bool(data.get("resolved"))


class OcrTab(QWidget):
    def __init__(self, main: "MainWindow"):
        super().__init__()
        self.main = main
        self.part_id = ""
        self.data: dict | None = None
        self.doubts: list[Doubt] = []
        self.lines: list[tuple[QTextCursor, dict]] = []
        self.current: Doubt | None = None
        self._loading = False
        self.save_timer = QTimer(self, singleShot=True, interval=700, timeout=self.save)

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        split = QSplitter(Qt.Horizontal)
        root.addWidget(split)
        self.view = ImageView()
        self.view.clicked.connect(self.on_image_click)
        split.addWidget(self.view)

        ed = QWidget(objectName="editor")
        el = QVBoxLayout(ed)
        el.setContentsMargins(0, 0, 0, 0)
        el.setSpacing(0)
        head = QHBoxLayout()
        head.setContentsMargins(12, 8, 12, 8)
        self.combo = QComboBox()
        self.combo.setMinimumWidth(220)
        self.combo.currentIndexChanged.connect(lambda: self.show_part(self.combo.currentData()))
        head.addWidget(self.combo)
        head.addStretch(1)
        self.conf = QLabel("")
        self.conf.setStyleSheet("color:#9097a3;")
        head.addWidget(self.conf)
        el.addLayout(head)
        self.edit = DoubtEdit()
        self.edit.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.edit.next_requested.connect(self.next_doubt)
        self.edit.approve_requested.connect(self.toggle_approve)
        self.edit.document().contentsChange.connect(self.on_change)
        self.edit.cursorPositionChanged.connect(self.on_cursor)
        el.addWidget(self.edit, 1)
        self.sugg = QFrame()
        self.sugg.setStyleSheet("background:#1b1d22;")
        self.sugg_lay = QHBoxLayout(self.sugg)
        self.sugg_lay.setContentsMargins(12, 8, 12, 8)
        el.addWidget(self.sugg)
        bottom = QHBoxLayout()
        bottom.setContentsMargins(12, 8, 12, 10)
        nb = QPushButton("Volgende twijfel   Tab")
        nb.clicked.connect(self.next_doubt)
        bottom.addWidget(nb)
        bottom.addStretch(1)
        self.ok_btn = QPushButton("Goedkeuren   Ctrl+Enter", objectName="primary")
        self.ok_btn.clicked.connect(self.toggle_approve)
        bottom.addWidget(self.ok_btn)
        el.addLayout(bottom)
        split.addWidget(ed)
        split.setSizes([620, 560])

        s = QShortcut(QKeySequence("Ctrl+Return"), self)
        s.setContext(Qt.WidgetWithChildrenShortcut)
        s.activated.connect(self.toggle_approve)
        self._set_sugg_text("")

    @property
    def prj(self):
        return self.main.prj

    # ------------------------------------------------------------ lijst
    def refresh(self, keep: str | None = None):
        prj = self.prj
        if not prj:
            return
        keep = keep or self.part_id
        self.combo.blockSignals(True)
        self.combo.clear()
        sel = -1
        for p in prj.parts:
            st = prj.state(p)
            if st.status not in ("ok", "check"):
                continue
            mark = {"approved": "✓ ", "review": "• ", "read": "• "}.get(st.ocr_status, "… ")
            self.combo.addItem(mark + p.label, p.id)
            if p.id == keep:
                sel = self.combo.count() - 1
        self.combo.blockSignals(False)
        if self.combo.count() == 0:
            self.part_id = ""
            self.view.set_image(None, "Nog geen verwerkte scans. Scan eerst in tabblad 1.")
            self._load_text(None)
            return
        if sel < 0:
            sel = next((i for i in range(self.combo.count())
                        if prj.state(prj.part_by_id(self.combo.itemData(i))).ocr_status != "approved"), 0)
        self.combo.setCurrentIndex(sel)
        self.show_part(self.combo.itemData(sel), force=True)

    def select_part(self, pid: str):
        i = self.combo.findData(pid)
        if i >= 0:
            self.combo.setCurrentIndex(i)

    def show_part(self, pid: str | None, force: bool = False):
        if not pid or (pid == self.part_id and not force and self.data is not None):
            return
        if self.part_id and self.save_timer.isActive():
            self.save_timer.stop()
            self.save()
        prj = self.prj
        p = prj.part_by_id(pid)
        self.part_id = pid
        img = load_image(prj.archive(p), 2600)
        self.view.set_image(img)
        data = read_ocr(prj.ocr_file(p))
        if data is None:
            self.view.set_boxes([])
            self._load_text(None, "De tekst wordt gelezen…" if self.main.is_pending(pid) else "Nog geen tekst gelezen.")
            return
        self._load_text(data)
        self.view.set_boxes([(ln["bbox"], "#4c8dff") for ln in data.get("lines", [])])
        if prj.state(p).ocr_status != "approved":
            QTimer.singleShot(0, self.next_doubt)

    # ------------------------------------------------------------ tekst
    def _load_text(self, data: dict | None, placeholder: str = ""):
        self._loading = True
        self.data = data
        self.doubts, self.lines, self.current = [], [], None
        doc = self.edit.document()
        self.edit.setPlainText(data.get("text", "") if data else "")
        self.edit.setPlaceholderText(placeholder)
        if data:
            n = len(self.edit.toPlainText())
            for d in data.get("doubts", []):
                if d["end"] <= n:
                    c = QTextCursor(doc)
                    c.setPosition(d["start"])
                    c.setPosition(d["end"], QTextCursor.KeepAnchor)
                    self.doubts.append(Doubt(c, d))
            for ln in data.get("lines", []):
                if "start" in ln and ln["end"] <= n:
                    c = QTextCursor(doc)
                    c.setPosition(ln["start"])
                    c.setPosition(ln["end"], QTextCursor.KeepAnchor)
                    self.lines.append((c, ln))
        self._loading = False
        self._apply_state()
        self.highlight()

    def _apply_state(self):
        st = self.prj.state(self.prj.part_by_id(self.part_id)) if self.part_id and self.prj else None
        approved = bool(st and st.ocr_status == "approved")
        self.edit.setReadOnly(approved or self.data is None)
        self.ok_btn.setEnabled(self.data is not None)
        self.ok_btn.setObjectName("approved" if approved else "primary")
        self.ok_btn.setText("Goedgekeurd ✓  ·  ontgrendelen" if approved else "Goedkeuren   Ctrl+Enter")
        self.ok_btn.style().unpolish(self.ok_btn)
        self.ok_btn.style().polish(self.ok_btn)
        if self.data:
            left = sum(1 for d in self.doubts if not d.resolved)
            self.conf.setText(f"{self.data.get('mean_score', 0) * 100:.0f}% gemiddeld · {left} twijfels")
            if approved:
                self._set_sugg_text("Goedgekeurd. De tekst is vergrendeld.")
            elif not self.current:
                self._set_sugg_text(f"{left} twijfelwoorden over. Druk op Tab of klik een oranje woord."
                                    if left else "Geen twijfels meer. Lees nog even mee en keur goed.")
        else:
            self.conf.setText("")

    def highlight(self):
        sels = []
        for d in self.doubts:
            sel = QTextEdit.ExtraSelection()
            fmt = QTextCharFormat()
            if d is self.current:
                fmt.setBackground(QColor(theme.WARN))
                fmt.setForeground(QColor("#111"))
            elif d.resolved:
                fmt.setBackground(QColor(31, 157, 99, 55))
                fmt.setForeground(QColor("#8ff0bf"))
            else:
                fmt.setBackground(QColor(240, 164, 0, 60))
                fmt.setForeground(QColor("#ffd27a"))
                fmt.setUnderlineStyle(QTextCharFormat.SingleUnderline)
                fmt.setUnderlineColor(QColor(theme.WARN))
            sel.format = fmt
            sel.cursor = d.cursor
            sels.append(sel)
        self.edit.setExtraSelections(sels)

    def on_change(self, pos: int, removed: int, added: int):
        if self._loading or not self.data:
            return
        end = pos + max(removed, added)
        for d in self.doubts:
            if not d.resolved and d.cursor.selectionStart() <= end and d.cursor.selectionEnd() >= pos:
                d.resolved = True
        self.save_timer.start()
        self.highlight()
        self._apply_state()

    def on_cursor(self):
        if self._loading or not self.data:
            return
        pos = self.edit.textCursor().position()
        hit = next((d for d in self.doubts if d.cursor.selectionStart() <= pos <= d.cursor.selectionEnd()
                    and not d.resolved), None)
        if hit is not self.current:
            self.current = hit
            self._focus_doubt(hit, move=False)

    def next_doubt(self):
        open_ = [d for d in self.doubts if not d.resolved]
        if not open_:
            self.current = None
            self.highlight()
            self._apply_state()
            return
        pos = self.current.cursor.selectionEnd() if self.current else self.edit.textCursor().position()
        after = [d for d in sorted(open_, key=lambda d: d.cursor.selectionStart()) if d.cursor.selectionStart() >= pos
                 and d is not self.current]
        target = after[0] if after else sorted(open_, key=lambda d: d.cursor.selectionStart())[0]
        self.current = target
        self._focus_doubt(target, move=True)

    def _focus_doubt(self, d: Doubt | None, move: bool):
        if d and move:
            c = QTextCursor(d.cursor)
            self.edit.blockSignals(True)
            self.edit.setTextCursor(c)
            self.edit.blockSignals(False)
            self.edit.ensureCursorVisible()
            self.edit.setFocus()
        self.highlight()
        boxes = [(ln["bbox"], "#4c8dff") for ln in (self.data or {}).get("lines", [])]
        if d:
            boxes.append((d.data["bbox"], theme.ACCENT))
            self._show_suggestions(d)
        else:
            self._apply_state()
        self.view.set_boxes(boxes)

    def _clear_sugg(self):
        while self.sugg_lay.count():
            w = self.sugg_lay.takeAt(0).widget()
            if w:
                w.hide()
                w.deleteLater()

    def _set_sugg_text(self, text: str):
        self._clear_sugg()
        lab = QLabel(text)
        lab.setStyleSheet("color:#9097a3;")
        self.sugg_lay.addWidget(lab)
        self.sugg_lay.addStretch(1)

    def _show_suggestions(self, d: Doubt):
        self._clear_sugg()
        word = d.cursor.selectedText()
        prj = self.prj
        extra = set(w for t in prj.release.tracklist for w in t.split()) if prj else set()
        opts = ocr.suggestions(word, self.main.corpus, extra)
        lab = QLabel(f"“{word}” ({d.data.get('score', 0) * 100:.0f}%)  vervangen door")
        lab.setStyleSheet("color:#9097a3;")
        self.sugg_lay.addWidget(lab)
        for o in opts:
            b = QPushButton(o, objectName="sugg")
            b.clicked.connect(lambda _=False, o=o, d=d: self.replace(d, o))
            self.sugg_lay.addWidget(b)
        keep = QPushButton("✓ zo laten", objectName="sugg")
        keep.clicked.connect(lambda _=False, d=d: self.keep(d))
        self.sugg_lay.addWidget(keep)
        self.sugg_lay.addStretch(1)

    def replace(self, d: Doubt, text: str):
        if self.edit.isReadOnly():
            return
        d.cursor.insertText(text)
        c = QTextCursor(d.cursor)
        c.setPosition(c.position() - len(text))
        c.setPosition(c.position() + len(text), QTextCursor.KeepAnchor)
        d.cursor = c
        d.resolved = True
        self.save_timer.start()
        self.next_doubt()

    def keep(self, d: Doubt):
        d.resolved = True
        self.save_timer.start()
        self.next_doubt()

    def on_image_click(self, x: float, y: float):
        for c, ln in self.lines:
            b = ln["bbox"]
            if b[0] <= x <= b[2] and b[1] <= y <= b[3]:
                cur = QTextCursor(c)
                cur.setPosition(c.selectionStart())
                self.edit.setTextCursor(cur)
                self.edit.ensureCursorVisible()
                self.edit.setFocus()
                return

    # ------------------------------------------------------------ opslaan en goedkeuren
    def save(self):
        if not self.data or not self.part_id or not self.prj:
            return
        p = self.prj.part_by_id(self.part_id)
        if not p:
            return
        self.data["text"] = self.edit.toPlainText()
        out = []
        for d in self.doubts:
            dd = dict(d.data)
            dd.update(start=d.cursor.selectionStart(), end=d.cursor.selectionEnd(), resolved=d.resolved,
                      word=d.cursor.selectedText())
            out.append(dd)
        self.data["doubts"] = out
        for c, ln in self.lines:
            ln["start"], ln["end"] = c.selectionStart(), c.selectionEnd()
        ocr.save(self.data, self.prj.ocr_file(p))

    def toggle_approve(self):
        if not self.data or not self.part_id:
            return
        p = self.prj.part_by_id(self.part_id)
        st = self.prj.state(p)
        self.save_timer.stop()
        if st.ocr_status == "approved":
            st.ocr_status = "review"
            st.approved_at = ""
            self.prj.add_log(f"Tekst ontgrendeld: {p.label}")
            self.prj.save()
            self._apply_state()
            self.main.toast("Ontgrendeld · wijziging wordt gelogd")
            self.main.parts_changed_light()
            return
        self.save()
        self.data["status"] = "approved"
        ocr.save(self.data, self.prj.ocr_file(p))
        st.ocr_status = "approved"
        st.approved_at = now()
        self.prj.add_log(f"Tekst goedgekeurd: {p.label}")
        self.prj.save()
        try:
            ocr.add_to_corpus(self.data["text"])
            self.main.corpus = ocr.load_corpus()
        except OSError:
            pass
        self.current = None
        self._apply_state()
        self.highlight()
        i = self.combo.findData(p.id)
        if i >= 0:
            self.combo.setItemText(i, "✓ " + p.label)
        self.main.after_approve(p)
