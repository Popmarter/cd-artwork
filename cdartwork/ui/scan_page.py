"""Scannen en controleren: de app neemt je per onderdeel bij de hand, scant via NAPS2 en laat voor en na zien."""
from __future__ import annotations

import subprocess
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QProcess, QSize, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QButtonGroup, QFileDialog, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QMenu, QMessageBox, QProgressBar, QPushButton, QStackedWidget, QVBoxLayout, QWidget)

from cdartwork import naps2, pipeline
from cdartwork.parts import extra, next_spread, placement
from cdartwork.project import FLAC
from cdartwork.ui import theme
from cdartwork.ui.dialogs import CropDialog, ProfileDialog
from cdartwork.ui.new_project import kinds_menu_items
from cdartwork.ui.widgets import GlassDiagram, ImageView, StatusDot, card, label, line_icon, load_image

if TYPE_CHECKING:
    from cdartwork.ui.main_window import MainWindow

INSTRUCT, BUSY, REVIEW = 0, 1, 2


class StepRow(QWidget):
    def __init__(self, n: int, name: str, state: str, current: bool):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 0, 10, 0)
        lay.setSpacing(12)
        mark = {"ok": "✓", "error": "!"}.get(state, str(n))
        lay.addWidget(StatusDot(mark, "now" if current and state in ("todo", "scanning", "processing") else state))
        lb = QLabel(name)
        if current:
            lb.setStyleSheet("font-weight:600;")
        lay.addWidget(lb, 1)

    def sizeHint(self):
        return QSize(240, 44)


class ScanPage(QWidget):
    def __init__(self, main: "MainWindow"):
        super().__init__()
        self.main = main
        self.proc: QProcess | None = None
        self.scan_part_id = ""
        self.scan_output = ""
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---- links: release en stappen
        side = QWidget(objectName="nav")
        side.setFixedWidth(300)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(16, 16, 16, 16)
        sl.setSpacing(10)
        back = QPushButton("  Projecten", objectName="link")
        back.setIcon(line_icon("back", theme.BRAND))
        back.clicked.connect(main.show_home)
        sl.addWidget(back, 0, Qt.AlignLeft)
        self.rel_title = label("", "subtitle", wrap=True)
        self.rel_sub = label("", "muted")
        sl.addWidget(self.rel_title)
        sl.addWidget(self.rel_sub)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        sl.addWidget(self.progress)
        self.progress_text = label("", "caption")
        sl.addWidget(self.progress_text)
        self.list = QListWidget()
        self.list.setFocusPolicy(Qt.NoFocus)
        self.list.currentRowChanged.connect(self._row_changed)
        sl.addWidget(self.list, 1)
        add = QPushButton("  Onderdeel toevoegen", objectName="subtle")
        add.setIcon(line_icon("plus"))
        self.add_menu = QMenu(add)
        for kind, name in kinds_menu_items():
            self.add_menu.addAction(name if kind != "booklet_spread" else "Booklet: volgende pagina's",
                                    lambda k=kind: self.add_part(k))
        add.setMenu(self.add_menu)
        sl.addWidget(add, 0, Qt.AlignLeft)
        done = QPushButton("Naar afronden")
        done.clicked.connect(main.show_finish)
        self.to_finish = done
        sl.addWidget(done)
        root.addWidget(side)

        # ---- rechts: de stap
        area = QWidget(objectName="layerRounded")
        al = QVBoxLayout(area)
        al.setContentsMargins(36, 26, 36, 26)
        al.setSpacing(18)
        head = QHBoxLayout()
        hc = QVBoxLayout()
        hc.setSpacing(2)
        self.eyebrow = label("", "eyebrow")
        self.title = label("", "title")
        hc.addWidget(self.eyebrow)
        hc.addWidget(self.title)
        head.addLayout(hc, 1)
        self.seg = QFrame(objectName="segbox")
        segl = QHBoxLayout(self.seg)
        segl.setContentsMargins(0, 0, 0, 0)
        segl.setSpacing(0)
        self.seg_group = QButtonGroup(self)
        for i, t in enumerate(("Voor", "Na", "Naast elkaar")):
            b = QPushButton(t, objectName="seg", checkable=True)
            self.seg_group.addButton(b, i)
            segl.addWidget(b)
        self.seg_group.button(2).setChecked(True)
        self.seg_group.idClicked.connect(self.set_compare)
        head.addWidget(self.seg, 0, Qt.AlignBottom)
        al.addLayout(head)
        self.modes = QStackedWidget()
        self.modes.addWidget(self._instruct_ui())
        self.modes.addWidget(self._busy_ui())
        self.modes.addWidget(self._review_ui())
        al.addWidget(self.modes, 1)
        root.addWidget(area, 1)

        def sc(key, fn):
            s = QShortcut(QKeySequence(key), self)
            s.setContext(Qt.WidgetWithChildrenShortcut)
            s.activated.connect(fn)
        sc("F5", self.scan)
        sc("Return", self.approve)
        sc("Enter", self.approve)
        sc("R", self.rescan)
        sc("C", self.adjust_crop)
        sc("D", self.rotate)
        sc("Down", lambda: self.select(self.list.currentRow() + 1))
        sc("Up", lambda: self.select(self.list.currentRow() - 1))
        sc("Delete", self.ask_delete)
        sc("Ctrl+Z", main.undo_delete)

    # ------------------------------------------------------------ onderdelen van de pagina
    def _instruct_ui(self) -> QWidget:
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(24)
        c, cl = card((24, 20, 24, 20), 14)
        self.glass = GlassDiagram()
        cl.addWidget(self.glass, 1)
        self.tips = QVBoxLayout()
        self.tips.setSpacing(6)
        cl.addLayout(self.tips)
        lay.addWidget(c, 1)
        col = QVBoxLayout()
        col.setSpacing(16)
        self.scan_btn = QPushButton("  Scan     F5", objectName="big")
        self.scan_btn.setIcon(line_icon("scanner", "white", 24))
        self.scan_btn.setIconSize(QSize(24, 24))
        self.scan_btn.setMinimumHeight(110)
        self.scan_btn.clicked.connect(self.scan)
        col.addWidget(self.scan_btn)
        a, alay = card((16, 14, 16, 14), 6)
        t = label("Na het scannen gebeurt automatisch")
        t.setStyleSheet("font-weight:600;")
        alay.addWidget(t)
        for line in ("Origineel opslaan (onaangeroerd)", "Rechtzetten en bijsnijden",
                     "Ontrasteren, stof weg, kleur en contrast", "Archief-TIFF, FLAC-tag-JPEG, Discogs-JPEG"):
            lb = label(line, wrap=True)
            lb.setStyleSheet(f"color:{theme.INK2};")
            alay.addWidget(lb)
        more = QPushButton("Alle standaardacties bekijken", objectName="link")
        more.clicked.connect(lambda: self.main.show_home(page=1))
        alay.addWidget(more, 0, Qt.AlignLeft)
        col.addWidget(a)
        self.prev_card, pl = card((14, 10, 14, 10), 2)
        self.prev_title = label("")
        self.prev_title.setStyleSheet("font-weight:600;")
        self.prev_sub = label("", "caption")
        pl.addWidget(self.prev_title)
        pl.addWidget(self.prev_sub)
        col.addWidget(self.prev_card)
        col.addStretch(1)
        row = QHBoxLayout()
        skip = QPushButton("Overslaan")
        skip.setToolTip("Later scannen; ga naar het volgende onderdeel")
        skip.clicked.connect(self.skip)
        imp = QPushButton("Bestand importeren")
        imp.setToolTip("Een eerder gemaakte scan als origineel gebruiken")
        imp.clicked.connect(self.import_file)
        row.addWidget(skip)
        row.addWidget(imp)
        col.addLayout(row)
        gone = QPushButton("Dit onderdeel is er niet", objectName="link")
        gone.clicked.connect(self.ask_delete)
        col.addWidget(gone, 0, Qt.AlignHCenter)
        cw = QWidget()
        cw.setLayout(col)
        cw.setFixedWidth(300)
        lay.addWidget(cw)
        return w

    def _busy_ui(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addStretch(1)
        self.busy_title = label("", "subtitle")
        self.busy_title.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.busy_title)
        bar = QProgressBar()
        bar.setRange(0, 0)
        bar.setFixedWidth(320)
        lay.addWidget(bar, 0, Qt.AlignHCenter)
        self.busy_text = label("", "muted", wrap=True)
        self.busy_text.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.busy_text)
        lay.addStretch(2)
        return w

    def _review_ui(self) -> QWidget:
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(20)
        views = QHBoxLayout()
        views.setSpacing(12)
        self.before_box, self.before = self._figure("Origineel · zoals de scanner hem gaf")
        self.after_box, self.after = self._figure("Bewerkt · rechtgezet, bijgesneden, verbeterd")
        views.addWidget(self.before_box, 1)
        views.addWidget(self.after_box, 1)
        lay.addLayout(views, 1)
        side = QVBoxLayout()
        side.setSpacing(12)
        a, self.actions_l = card((16, 14, 16, 14), 8)
        side.addWidget(a)
        self.warnbar = QFrame(objectName="warnbar")
        wl = QVBoxLayout(self.warnbar)
        wl.setContentsMargins(12, 8, 12, 8)
        self.warn_text = label("", wrap=True)
        wl.addWidget(self.warn_text)
        side.addWidget(self.warnbar)
        o, ol = card((16, 12, 16, 12), 3)
        t = label("Weggeschreven")
        t.setStyleSheet("font-weight:600;")
        ol.addWidget(t)
        self.written = label("", "caption", wrap=True)
        ol.addWidget(self.written)
        side.addWidget(o)
        side.addStretch(1)
        self.approve_btn = QPushButton("Goedkeuren en volgende     Enter", objectName="primary")
        self.approve_btn.setMinimumHeight(40)
        self.approve_btn.clicked.connect(self.approve)
        side.addWidget(self.approve_btn)
        r1 = QHBoxLayout()
        r1.setSpacing(8)
        rescan = QPushButton("Opnieuw scannen  R")
        rescan.clicked.connect(self.rescan)
        crop = QPushButton("Bijsnijden  C")
        crop.setIcon(line_icon("crop"))
        crop.clicked.connect(self.adjust_crop)
        r1.addWidget(rescan)
        r1.addWidget(crop)
        side.addLayout(r1)
        rot = QPushButton("Kwartslag draaien  D")
        rot.setIcon(line_icon("rotate"))
        rot.clicked.connect(self.rotate)
        side.addWidget(rot)
        sw = QWidget()
        sw.setLayout(side)
        sw.setFixedWidth(340)
        lay.addWidget(sw)
        return w

    def _figure(self, caption: str) -> tuple[QWidget, ImageView]:
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        lay.addWidget(label(caption, "caption"))
        v = ImageView()
        v.setStyleSheet("border-radius:6px;")
        lay.addWidget(v, 1)
        return box, v

    # ------------------------------------------------------------ gegevens
    @property
    def prj(self):
        return self.main.prj

    def current_part(self):
        it = self.list.currentItem()
        return self.prj.part_by_id(it.data(Qt.UserRole)) if (it and self.prj) else None

    def refresh(self, keep: str | None = None):
        prj = self.prj
        if not prj:
            return
        cur = self.current_part()
        keep = keep or (cur.id if cur else None)
        if keep is None:
            nxt = prj.next_todo()
            keep = nxt.id if nxt else (prj.parts[0].id if prj.parts else None)
        r = prj.release
        self.rel_title.setText(r.title or "Zonder titel")
        self.rel_sub.setText(f"{r.artist or 'Onbekend'} · {r.packaging_name}")
        ok, _done, total = prj.counts()
        self.progress.setRange(0, max(1, total))
        self.progress.setValue(ok)
        self.progress_text.setText(f"{ok} van {total} onderdelen klaar")
        self.to_finish.setVisible(ok == total and total > 0)
        self.list.blockSignals(True)
        self.list.clear()
        sel = 0
        for i, p in enumerate(prj.parts):
            it = QListWidgetItem()
            it.setData(Qt.UserRole, p.id)
            row = StepRow(i + 1, p.label, prj.state(p).status, p.id == keep)
            it.setSizeHint(row.sizeHint())
            self.list.addItem(it)
            self.list.setItemWidget(it, row)
            if p.id == keep:
                sel = i
        if prj.parts:
            self.list.setCurrentRow(sel)
        self.list.blockSignals(False)
        self.show_current()

    def _row_changed(self, _row: int):
        p = self.current_part()
        if p:
            self.refresh(p.id)

    def select(self, i: int):
        n = self.list.count()
        if n:
            self.list.setCurrentRow(max(0, min(n - 1, i)))

    def show_part(self, pid: str):
        self.refresh(pid)

    def show_current(self):
        p = self.current_part()
        prj = self.prj
        if not p:
            return
        st = prj.state(p)
        i, n = prj.index(p) + 1, len(prj.parts)
        self.title.setText(p.label)
        busy = st.status in ("scanning", "processing") or self.main.is_pending(p.id)
        if busy:
            self.eyebrow.setText(f"Stap {i} van {n}")
            self.seg.hide()
            self.modes.setCurrentIndex(BUSY)
            if st.status == "scanning":
                prof = self.main.s.naps2_profile if self.main.s.naps2_use_profile else "vaste instellingen"
                self.busy_title.setText("Scannen…")
                self.busy_text.setText(f"NAPS2 scant met het profiel {prof}. Laat de klep dicht tot het klaar is.")
            else:
                self.busy_title.setText("Standaardacties worden toegepast…")
                self.busy_text.setText("Rechtzetten, bijsnijden, ontrasteren, stof weg, kleur en contrast, "
                                       "en de JPEG's voor FLAC-tags en Discogs.")
            return
        if st.status in ("review", "ok"):
            self.eyebrow.setText(f"Stap {i} van {n} · " + ("goedgekeurd" if st.status == "ok" else "controle"))
            self.seg.show()
            self.modes.setCurrentIndex(REVIEW)
            self._fill_review(p)
            return
        self.eyebrow.setText(f"Stap {i} van {n}")
        self.seg.hide()
        self.modes.setCurrentIndex(INSTRUCT)
        mm = p.expected_mm
        if mm:
            size = (min(mm), max(mm)) if p.foldout else (max(mm), min(mm)) if p.kind != "disc" else mm
            self.glass.set_item(size, f"{p.label} hier", round_=p.kind == "disc")
        else:
            self.glass.set_item(None, "")
        tips = placement(p)
        if st.status == "error":
            tips = [f"<span style='color:{theme.DANGER}'>Vorige poging mislukt: {st.error}</span>"] + tips
        _clear(self.tips)
        k = 0
        for t in tips:
            lb = label("", wrap=True)
            lb.setTextFormat(Qt.RichText)
            if t.startswith("<span"):
                lb.setText(t)
            else:
                k += 1
                lb.setText(f"<b style='color:{theme.BRAND}'>{k}</b>&nbsp;&nbsp;"
                           f"<span style='color:{theme.INK2}'>{t}</span>")
            self.tips.addWidget(lb)
            lb.show()
        self.scan_btn.setEnabled(self.proc is None)
        prev = next((q for q in reversed(prj.parts[:prj.index(p)]) if prj.state(q).status in ("review", "ok")), None)
        self.prev_card.setVisible(prev is not None)
        if prev:
            ps = prj.state(prev)
            self.prev_title.setText(f"Vorige: {prev.label}")
            mm2 = f"{ps.size_mm[0]:.1f} × {ps.size_mm[1]:.1f} mm".replace(".", ",") if ps.size_mm else ""
            self.prev_sub.setText(("Goedgekeurd" if ps.status == "ok" else "Nog controleren") + (f" · {mm2}" if mm2 else ""))
            self.prev_sub.setStyleSheet(f"color:{theme.OK if ps.status == 'ok' else theme.WARN};")

    def _fill_review(self, p):
        prj, st = self.prj, self.prj.state(p)
        self.before.set_image(load_image(prj.original(p)), "Origineel wordt geladen…")
        self.after.set_image(load_image(prj.archive(p)), "Bewerkte versie wordt geladen…")
        self.set_compare(self.seg_group.checkedId())
        _clear(self.actions_l)
        t = label("Standaardacties")
        t.setStyleSheet("font-weight:600;")
        self.actions_l.addWidget(t)
        for name, detail in st.actions or [["Verwerkt", ""]]:
            row = QHBoxLayout()
            row.setSpacing(10)
            ic = QLabel()
            ic.setPixmap(line_icon("check", theme.OK, 16).pixmap(16, 16))
            ic.setAlignment(Qt.AlignTop)
            row.addWidget(ic)
            col = QVBoxLayout()
            col.setSpacing(0)
            col.addWidget(label(name))
            if detail:
                col.addWidget(label(detail, "caption", wrap=True))
            row.addLayout(col, 1)
            self.actions_l.addLayout(row)
        self.warnbar.setVisible(bool(st.warnings) and st.status != "ok")
        self.warn_text.setText("Even controleren: " + "; ".join(st.warnings))
        info = self.main.outputs.get(p.id, {})
        lines = [f"1 Originelen · {prj.original(p).name}"]
        if st.size_px:
            lines.append(f"2 Archief · {prj.archive(p).name} · {st.size_px[0]} × {st.size_px[1]} px")
        for f in info.get("flac", []):
            lines.append(f"3 FLAC-tags · {f['file']}" + (f" · {f['bytes'] // 1000} kB" if f.get("bytes") else ""))
        for f in info.get("discogs", []):
            lines.append(f"4 Discogs · {f['file']}" + (f" · {f['bytes'] // 1000} kB" if f.get("bytes") else ""))
        if not info:
            lines.append("3 en 4 worden bijgewerkt…")
        self.written.setText("<br>".join(lines))
        self.approve_btn.setText("Goedgekeurd · volgende     Enter" if st.status == "ok" else
                                 "Goedkeuren en volgende     Enter")

    def set_compare(self, i: int):
        self.seg_group.button(i).setChecked(True)
        self.before_box.setVisible(i != 1)
        self.after_box.setVisible(i != 0)

    # ------------------------------------------------------------ acties
    def approve(self):
        p = self.current_part()
        if not p or self.modes.currentIndex() != REVIEW:
            return
        st = self.prj.state(p)
        if st.status == "review":
            pipeline.approve(self.prj, p)
            self.prj.save()
        nxt = self.prj.next_todo(p)
        if nxt is None:
            self.main.show_finish()
            return
        self.refresh(nxt.id)

    def skip(self):
        p = self.current_part()
        if not p:
            return
        nxt = self.prj.next_todo(p)
        if nxt is None or nxt is p:
            self.main.toast("Er is geen ander onderdeel meer te doen")
            return
        self.refresh(nxt.id)

    def rotate(self):
        p = self.current_part()
        if not p or self.modes.currentIndex() != REVIEW:
            return
        st = self.prj.state(p)
        new = (st.quarter + 3) % 4  # een kwartslag rechtsom
        ov = dict(st.override or {})
        ov["quarter"] = new
        st.override = ov
        mm = p.expected_mm
        if mm and not p.foldout and abs(mm[0] - mm[1]) > 0.1 * max(mm) and new in (1, 3):
            self.main.s.default_quarter = new  # volgende keer meteen goed
            self.main.s.save()
        self._reprocess(p, "Gedraaid")

    def adjust_crop(self):
        p = self.current_part()
        if not p or self.modes.currentIndex() != REVIEW:
            return
        st = self.prj.state(p)
        dlg = CropDialog(self.prj.original(p), st.override, self, expected_mm=p.expected_mm, quarter=st.quarter)
        r = dlg.exec()
        if r == 0:
            return
        st.override = dlg.result_override if r == 1 else None
        self._reprocess(p, "Kader " + ("handmatig aangepast" if st.override else "weer automatisch"))

    def _reprocess(self, p, msg: str):
        st = self.prj.state(p)
        st.status = "processing"
        self.prj.add_log(f"{msg}: {p.label}")
        self.prj.save()
        self.main.enqueue_process(p)
        self.refresh(p.id)

    # ------------------------------------------------------------ scannen
    def _check_naps2(self) -> bool:
        s = self.main.s
        if not Path(s.naps2_console).is_file():
            QMessageBox.warning(self, "NAPS2 niet gevonden",
                                f"NAPS2.Console.exe is niet gevonden op:\n{s.naps2_console}\n\n"
                                "Installeer NAPS2 (naps2.com) of kies het juiste pad bij Standaardacties.")
            return False
        if s.naps2_use_profile and not naps2.profile_exists(s.naps2_profile):
            if ProfileDialog(s, self).exec() == 0:
                return False
        while s.naps2_use_profile:
            problems = naps2.profile_problems(s.naps2_profile)
            if not problems:
                break
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Warning)
            box.setWindowTitle("NAPS2-profiel controleren")
            box.setText(f"Het profiel {s.naps2_profile} is niet goed ingesteld:")
            box.setInformativeText("\n".join("• " + x for x in problems) +
                                   "\n\nPas het profiel aan in NAPS2 (Profielen → Bewerken) en klik op Opnieuw controleren.")
            open_b = box.addButton("NAPS2 openen", QMessageBox.ActionRole)
            again = box.addButton("Opnieuw controleren", QMessageBox.ActionRole)
            anyway = box.addButton("Toch scannen", QMessageBox.DestructiveRole)
            box.addButton("Annuleren", QMessageBox.RejectRole)
            box.setDefaultButton(again)
            box.exec()
            b = box.clickedButton()
            if b is open_b:
                try:
                    subprocess.Popen([str(naps2.gui_exe(s.naps2_console))])
                except OSError:
                    pass
            elif b is anyway:
                break
            elif b is not again:
                return False
        return True

    def scan(self):
        p = self.current_part()
        if not p or self.proc is not None:
            return
        st = self.prj.state(p)
        if st.status in ("review", "ok", "processing", "scanning"):
            nxt = next((q for q in self.prj.parts if self.prj.state(q).status in ("todo", "error")), None)
            if nxt is None:
                self.main.toast("Alle onderdelen zijn gescand")
                return
            self.refresh(nxt.id)
            p = nxt
        self._run_naps2(p, None)

    def rescan(self):
        p = self.current_part()
        if not p or self.proc is not None:
            return
        st = self.prj.state(p)
        if st.status in ("review", "ok", "error"):
            if self.main.is_pending(p.id):
                self.main.toast("Wacht tot de verwerking klaar is")
                return
            self.prj.replace_original(p)
            self.prj.save()
        self._run_naps2(p, None)

    def import_file(self):
        p = self.current_part()
        if not p or self.proc is not None:
            return
        f, _ = QFileDialog.getOpenFileName(self, "Scan importeren", str(Path.home()),
                                           "Afbeeldingen (*.tif *.tiff *.png *.jpg *.jpeg *.bmp *.pdf)")
        if not f:
            return
        if self.prj.state(p).status in ("review", "ok", "error"):
            self.prj.replace_original(p)
        self._run_naps2(p, f)

    def _run_naps2(self, part, import_path: str | None):
        if not self._check_naps2():
            return
        s = self.main.s
        out = self.prj.original(part)
        out.parent.mkdir(parents=True, exist_ok=True)
        if import_path:
            args = ["-i", import_path, "-n", "0", "-o", str(out), "--tiffcomp", "lzw", "-f", "-v"]
        else:
            args = naps2.scan_args(out, s.naps2_profile, s.naps2_use_profile, full_glass=part.foldout)
        self.prj.state(part).status = "scanning"
        self.prj.add_log(("Import" if import_path else "Scan") + f": {naps2.command_line(s.naps2_console, args)}")
        self.scan_part_id, self.scan_output = part.id, ""
        self.proc = QProcess(self)
        self.proc.setProcessChannelMode(QProcess.MergedChannels)
        self.proc.readyRead.connect(self._read_proc)
        self.proc.finished.connect(self._scan_done)
        self.proc.errorOccurred.connect(lambda e: self._scan_done(-1, None))
        self.proc.start(s.naps2_console, args)
        self.refresh(part.id)
        self.main.update_status("Scannen via NAPS2…")

    def _read_proc(self):
        if self.proc:
            txt = bytes(self.proc.readAll()).decode("utf-8", "replace")
            self.scan_output += txt
            last = [ln for ln in txt.splitlines() if ln.strip()]
            if last:
                self.main.update_status(f"NAPS2: {last[-1][:120]}")

    def _scan_done(self, code, _status):
        if self.proc is None:
            return
        proc, self.proc = self.proc, None
        proc.deleteLater()
        part = self.prj.part_by_id(self.scan_part_id) if self.prj else None
        if not part:
            return
        st = self.prj.state(part)
        out = self.prj.original(part)
        if code == 0 and out.exists() and out.stat().st_size > 0:
            st.status = "processing"
            self.prj.add_log(f"Gescand: {part.label}")
            self.prj.save()
            self.main.enqueue_process(part)
        else:
            msg = self.scan_output.strip().splitlines()[-1] if self.scan_output.strip() else "geen scan ontvangen"
            st.status, st.error = "error", msg
            self.prj.add_log(f"Scan mislukt: {part.label}: {msg}")
            self.prj.save()
            self.main.toast(f"Scan mislukt: {msg}")
        self.refresh(part.id)
        self.main.update_status()

    # ------------------------------------------------------------ onderdelen
    def add_part(self, kind: str):
        if not self.prj:
            return
        if kind == "booklet_spread":
            part, pos = next_spread(self.prj.parts)
        else:
            part, pos = extra(kind, self.prj.parts), len(self.prj.parts)
        self.prj.insert(part, pos)
        self.refresh(part.id)
        self.main.toast(f"{part.label} toegevoegd")

    def ask_delete(self):
        p = self.current_part()
        if not p:
            return
        st = self.prj.state(p)
        if st.status in ("scanning", "processing") or self.main.is_pending(p.id) or (self.proc and self.scan_part_id == p.id):
            self.main.toast("Wacht tot de scan en verwerking klaar zijn")
            return
        if len(self.prj.parts) < 2:
            self.main.toast("Minstens één onderdeel is nodig")
            return
        if st.status != "todo":
            box = QMessageBox(self)
            box.setWindowTitle("Onderdeel verwijderen")
            box.setText(f"{p.label} verwijderen?")
            box.setInformativeText("Dit onderdeel is al gescand. Het origineel en de archiefversie gaan naar de map "
                                   "_verwijderd. Met Ctrl+Z zet je het terug.")
            yes = box.addButton("Verwijderen", QMessageBox.DestructiveRole)
            cancel = box.addButton("Annuleren", QMessageBox.RejectRole)
            box.setDefaultButton(cancel)
            box.exec()
            if box.clickedButton() is not yes:
                return
        self.main.delete_part(p)


def _clear(layout):
    while layout.count():
        it = layout.takeAt(0)
        if it.widget():
            w = it.widget()
            w.hide()
            w.setParent(None)
            w.deleteLater()
        elif it.layout():
            _clear(it.layout())


def flac_cover(prj) -> Path:
    return prj.folder / FLAC / "cover.jpg"
