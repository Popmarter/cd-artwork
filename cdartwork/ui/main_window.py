"""Hoofdvenster: bovenbalk, de twee delen van de app, statusbalk en de achtergrondwachtrij."""
from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QButtonGroup, QFileDialog, QFrame, QHBoxLayout, QLabel, QListWidget, QMainWindow,
                               QMessageBox, QPushButton, QStackedWidget, QVBoxLayout, QWidget)

from cdartwork import __version__, inlay, ocr, pipeline
from cdartwork.config import Settings, can_write
from cdartwork.export import all_approved, export_txt
from cdartwork.project import DISCOGS, Project
from cdartwork.ui.dialogs import NewReleaseDialog, SettingsDialog
from cdartwork.ui.fields_tab import FieldsTab
from cdartwork.ui.ocr_tab import OcrTab
from cdartwork.ui.scan_tab import ScanTab
from cdartwork.ui.widgets import Toast, Worker


class Welcome(QWidget):
    def __init__(self, main: "MainWindow"):
        super().__init__()
        self.main = main
        outer = QVBoxLayout(self)
        outer.addStretch(1)
        row = QHBoxLayout()
        row.addStretch(1)
        card = QFrame(objectName="card")
        card.setFixedWidth(560)
        cl = QVBoxLayout(card)
        cl.setContentsMargins(28, 26, 28, 26)
        cl.setSpacing(12)
        t = QLabel("CD-Artwork-Scanner")
        t.setStyleSheet("font-size:24pt;font-weight:800;")
        cl.addWidget(t)
        sub = QLabel("Scan booklet en inlay archiefwaardig via NAPS2, maak Discogs-afbeeldingen en zet alle tekst "
                     "om naar een gecontroleerd txt-bestand.")
        sub.setWordWrap(True)
        sub.setStyleSheet("color:#9097a3;")
        cl.addWidget(sub)
        b = QHBoxLayout()
        new = QPushButton("Nieuwe release", objectName="primary")
        new.clicked.connect(main.new_release)
        op = QPushButton("Release openen…")
        op.clicked.connect(main.open_release)
        b.addWidget(new)
        b.addWidget(op)
        cl.addLayout(b)
        self.warn = QLabel("")
        self.warn.setWordWrap(True)
        self.warn.setStyleSheet("color:#f0a400;")
        cl.addWidget(self.warn)
        rl = QLabel("Recent")
        rl.setStyleSheet("color:#9097a3;margin-top:8px;")
        cl.addWidget(rl)
        self.recent = QListWidget()
        self.recent.setMinimumHeight(160)
        self.recent.itemActivated.connect(lambda it: main.load_project(Path(it.data(Qt.UserRole))))
        self.recent.itemClicked.connect(lambda it: main.load_project(Path(it.data(Qt.UserRole))))
        cl.addWidget(self.recent)
        row.addWidget(card)
        row.addStretch(1)
        outer.addLayout(row)
        outer.addStretch(2)

    def refresh(self):
        from PySide6.QtWidgets import QListWidgetItem
        self.recent.clear()
        for f in self.main.s.recent:
            if (Path(f) / "project.json").exists():
                it = QListWidgetItem(Path(f).name)
                it.setData(Qt.UserRole, f)
                self.recent.addItem(it)
        if not Path(self.main.s.naps2_console).is_file():
            self.warn.setText("NAPS2 is niet gevonden. Installeer NAPS2 (naps2.com) of kies het pad bij Instellingen.")
        else:
            self.warn.setText("")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.s = Settings.load()
        self.prj: Project | None = None
        self.discogs_map: dict[str, list[dict]] = {}
        self.pending: dict[str, int] = {}
        self.last_delete: dict | None = None
        self.corpus = ocr.load_corpus()
        self.setWindowTitle("CD-Artwork-Scanner")
        self.resize(1360, 860)

        self.worker = Worker()
        self.worker.done.connect(self.on_job)
        self.worker.busy.connect(lambda n: self.update_status())
        self.worker.start()

        central = QWidget()
        cv = QVBoxLayout(central)
        cv.setContentsMargins(0, 0, 0, 0)
        cv.setSpacing(0)
        cv.addWidget(self._topbar())
        self.stack = QStackedWidget()
        self.welcome = Welcome(self)
        self.scan_tab = ScanTab(self)
        self.ocr_tab = OcrTab(self)
        self.fields_tab = FieldsTab(self)
        self.stack.addWidget(self.welcome)
        self.stack.addWidget(self.scan_tab)
        self.stack.addWidget(self.ocr_tab)
        self.stack.addWidget(self.fields_tab)
        cv.addWidget(self.stack, 1)
        self.setCentralWidget(central)
        self.toast_w = Toast(central)

        sb = self.statusBar()
        self.st_msg = QLabel("")
        self.st_right = QLabel("")
        sb.addWidget(self.st_msg, 1)
        sb.addPermanentWidget(self.st_right)

        QShortcut(QKeySequence("Ctrl+E"), self, activated=self.export)
        QShortcut(QKeySequence("Ctrl+N"), self, activated=self.new_release)
        QShortcut(QKeySequence("Ctrl+O"), self, activated=self.open_release)
        self.set_tab(0)
        self.welcome.refresh()
        self.update_status()

    # ------------------------------------------------------------ bovenbalk
    def _topbar(self) -> QWidget:
        bar = QWidget(objectName="topbar")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(14, 8, 14, 8)
        lay.setSpacing(12)
        logo = QLabel("◉  CD-Artwork-Scanner", objectName="logo")
        logo.setStyleSheet("color:white;")
        lay.addWidget(logo)
        self.rel_label = QLabel("")
        self.rel_label.setStyleSheet("color:#9097a3;")
        lay.addWidget(self.rel_label, 1)
        seg = QFrame(objectName="segbox")
        sl = QHBoxLayout(seg)
        sl.setContentsMargins(3, 3, 3, 3)
        sl.setSpacing(2)
        self.tabs = QButtonGroup(self)
        for i, t in enumerate(["1  Scannen", "2  Tekst lezen", "3  Discogs-velden"]):
            b = QPushButton(t, objectName="tab", checkable=True)
            self.tabs.addButton(b, i + 1)
            sl.addWidget(b)
        self.tabs.idClicked.connect(self.set_tab)
        lay.addWidget(seg)
        for text, fn, tip in (("Nieuw", self.new_release, "Ctrl+N"), ("Openen", self.open_release, "Ctrl+O"),
                              ("Map", self.open_folder, "Releasemap openen in Verkenner"),
                              ("Exporteren", self.export, "Tekst exporteren naar txt (Ctrl+E)"),
                              ("Instellingen", self.settings, "")):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            lay.addWidget(b)
            if text in ("Map", "Exporteren"):
                b.setEnabled(False)
                setattr(self, f"btn_{text.lower()}", b)
        return bar

    def set_tab(self, i: int):
        if i and not self.prj:
            i = 0
        self.stack.setCurrentIndex(i)
        for b in self.tabs.buttons():
            b.setEnabled(self.prj is not None)
        if i:
            self.tabs.button(i).setChecked(True)
        if i == 2:
            self.ocr_tab.refresh(self.scan_tab.current_id())
        elif i == 3:
            self.fields_tab.refresh()
        elif i == 1:
            self.scan_tab.refresh()
            self.scan_tab.list.setFocus()
        self.update_status()

    # ------------------------------------------------------------ releases
    def ensure_archive_root(self) -> bool:
        """Controleert of de archiefmap schrijfbaar is; zo niet, legt uit waarom en laat een andere map kiezen."""
        while not can_write(self.s.archive_root):
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Warning)
            box.setWindowTitle("Archiefmap niet bruikbaar")
            box.setText(f"CD-Artwork-Scanner kan niet schrijven in:\n{self.s.archive_root}")
            box.setInformativeText(
                "Meestal komt dit door Windows-beveiliging: bij 'Beveiligde mappen' (ransomwarebeveiliging) mogen "
                "onbekende apps niet schrijven in Documenten, Afbeeldingen of het Bureaublad. Dat geldt ook voor NAPS2.\n\n"
                "Kies een map daarbuiten, bijvoorbeeld C:\\Users\\<naam>\\CD Artwork of een map op een andere schijf. "
                "Of sta CD-Artwork-Scanner en NAPS2 toe via Windows-beveiliging → Virus- en bedreigingsbeveiliging → "
                "Ransomwarebeveiliging → Een app toestaan via Beveiligde mappen.")
            pick = box.addButton("Andere map kiezen…", QMessageBox.AcceptRole)
            retry = box.addButton("Opnieuw proberen", QMessageBox.ActionRole)
            box.addButton("Annuleren", QMessageBox.RejectRole)
            box.setDefaultButton(pick)
            box.exec()
            if box.clickedButton() is pick:
                d = QFileDialog.getExistingDirectory(self, "Archiefmap kiezen", str(Path.home()))
                if d:
                    self.s.archive_root = d
                    self.s.save()
            elif box.clickedButton() is not retry:
                return False
        return True

    def new_release(self):
        if not self.ensure_archive_root():
            return
        dlg = NewReleaseDialog(self.s, self)
        if not dlg.exec():
            return
        rel, btype, pages, inlay, obi = dlg.result_values()
        try:
            prj = Project.create(Path(self.s.archive_root), rel, btype, pages, inlay, obi)
        except OSError as e:
            QMessageBox.warning(self, "Nieuwe release", f"Kon de releasemap niet maken:\n{e}")
            return
        self.load_project(prj.folder, prj)

    def open_release(self):
        start = self.s.archive_root if Path(self.s.archive_root).exists() else str(Path.home())
        d = QFileDialog.getExistingDirectory(self, "Releasemap openen", start)
        if d:
            if not (Path(d) / "project.json").exists():
                QMessageBox.information(self, "Release openen", "Deze map bevat geen project.json van CD-Artwork-Scanner.")
                return
            self.load_project(Path(d))

    def load_project(self, folder: Path, prj: Project | None = None):
        try:
            self.prj = prj or Project.load(folder)
        except (OSError, ValueError, KeyError) as e:
            QMessageBox.warning(self, "Release openen", f"Kon de release niet openen:\n{e}")
            return
        self.discogs_map = {}
        self.last_delete = None
        self.s.add_recent(str(self.prj.folder))
        self.s.save()
        r = self.prj.release
        self.rel_label.setText(f"<b style='color:white'>{r.display}</b>  ·  {r.year}  ·  {r.label} {r.catno}".strip(" ·"))
        self.btn_map.setEnabled(True)
        self.btn_exporteren.setEnabled(True)
        # ontbrekende afgeleiden aanvullen (bijvoorbeeld na een crash)
        for p in self.prj.parts:
            st = self.prj.state(p)
            if st.status in ("ok", "check") and not self.prj.archive(p).exists() and self.prj.original(p).exists():
                st.status = "processing"
                self.enqueue_process(p)
            elif st.status in ("ok", "check") and st.ocr_status == "none":
                self.enqueue_ocr(p)
        self.enqueue_discogs()
        self.set_tab(1)

    # ------------------------------------------------------------ wachtrij
    def _track(self, pid: str, delta: int):
        self.pending[pid] = self.pending.get(pid, 0) + delta
        if self.pending[pid] <= 0:
            self.pending.pop(pid, None)

    def is_pending(self, pid: str) -> bool:
        return pid in self.pending

    def enqueue_process(self, part, reread: bool = True):
        prj, s = self.prj, self.s
        self._track(part.id, 1)
        self.worker.submit("process", part.id, lambda: pipeline.process_part(prj, part, s))
        self._reread = getattr(self, "_reread", {})
        self._reread[part.id] = reread

    def enqueue_ocr(self, part):
        prj, s = self.prj, self.s
        self._track(part.id, 1)
        self.worker.submit("ocr", part.id, lambda: pipeline.read_text(prj, part, s))

    def enqueue_discogs(self):
        prj, s = self.prj, self.s
        self.worker.submit("discogs", "", lambda: pipeline.rebuild_discogs(prj, s))

    def on_job(self, kind: str, pid: str, res, err: str):
        if pid:
            self._track(pid, -1)
        prj = self.prj
        if prj is None:
            return
        part = prj.part_by_id(pid) if pid else None
        if kind == "process" and part:
            st = prj.state(part)
            if err:
                st.status, st.error = "error", err
                self.toast(f"{part.label}: {err}")
            else:
                txt = f"{part.label}: rechtgezet en bijgesneden"
                self.toast(txt + (f" · {st.warnings[0]}" if st.warnings else ", Discogs-versie volgt"))
                if part.kind == "inlay_back" and not prj.release.ean:
                    arch = prj.archive(part)
                    self.worker.submit("barcode", part.id, lambda: pipeline.detect_barcode(arch))
                    self._track(part.id, 1)
                if getattr(self, "_reread", {}).get(part.id, True) or st.ocr_status == "none":
                    st.ocr_status = "none"
                    self.enqueue_ocr(part)
                self.enqueue_discogs()
            prj.save()
        elif kind == "ocr" and part:
            if err:
                self.toast(f"Tekst lezen mislukt voor {part.label}: {err}")
            prj.save()
            if self.stack.currentIndex() == 2:
                if pid == self.ocr_tab.part_id:
                    self.ocr_tab.show_part(pid, force=True)
                else:
                    self.ocr_tab.refresh()
        elif kind == "discogs":
            if err:
                self.toast(f"Discogs-map: {err}")
            else:
                m: dict[str, list[dict]] = {}
                for info in res or []:
                    m.setdefault(info["part"], []).append(info)
                self.discogs_map = m
        elif kind == "barcode" and res:
            prj.release.ean = res
            prj.add_log(f"Barcode gelezen: {res}")
            prj.save()
        if self.stack.currentIndex() == 1 and kind in ("process", "ocr", "discogs"):
            self.scan_tab.refresh()
        self.update_status()

    # ------------------------------------------------------------ onderdelen
    def delete_part(self, part):
        undo = self.prj.delete(part)
        self.last_delete = undo
        self.scan_tab.refresh()
        self.enqueue_discogs()
        self.toast(f"{part.label} verwijderd" + (" · bestanden naar _verwijderd" if undo["moved"] else ""),
                   "Ongedaan maken", self.undo_delete)
        self.update_status()

    def undo_delete(self):
        if not self.last_delete or not self.prj:
            return
        part = self.prj.undo_delete(self.last_delete)
        self.last_delete = None
        self.scan_tab.refresh(part.id)
        self.enqueue_discogs()
        self.toast(f"{part.label} teruggezet")
        self.update_status()

    def after_parts_changed(self):
        self.enqueue_discogs()
        self.update_status()

    def parts_changed_light(self):
        self.update_status()

    # ------------------------------------------------------------ goedkeuren en exporteren
    def after_approve(self, part):
        prj = self.prj
        self.update_status()
        if part.kind in inlay.SOURCE_KINDS and inlay.inlay_ready(prj):
            try:
                out = inlay.write_inlay_text(prj)
                self.update_status(f"{out.name} opgeslagen · de Discogs-velden staan klaar in tabblad 3")
            except OSError as e:
                self.toast(f"Inlay-tekst niet opgeslagen: {e}")
        self._continue_after_approve(part)

    def _continue_after_approve(self, part):
        prj = self.prj
        if not prj:
            return
        order = [p for p in prj.parts if prj.state(p).status in ("ok", "check")]
        idx = order.index(part) if part in order else -1
        rest = order[idx + 1:] + order[:max(idx, 0)]
        nxt = next((p for p in rest if prj.state(p).ocr_status != "approved"), None)
        if nxt and self.s.auto_advance:
            self.toast(f"Goedgekeurd · door naar {nxt.label}")
            QTimer.singleShot(500, lambda: self.ocr_tab.select_part(nxt.id))
            return
        if not nxt and all_approved(prj) and self.s.auto_export:
            out = export_txt(prj)
            self.toast(f"Alles goedgekeurd · {out.name} opgeslagen in Tekst", "Map openen",
                       lambda: os.startfile(out.parent))
            self.update_status()
            return
        self.toast("Goedgekeurd")

    def export(self):
        if not self.prj:
            return
        if not all_approved(self.prj):
            box = QMessageBox(self)
            box.setWindowTitle("Exporteren")
            box.setText("Nog niet alle tekst is goedgekeurd.")
            box.setInformativeText("Toch exporteren? Elke niet-goedgekeurde scan krijgt de markering [NIET GECONTROLEERD].")
            yes = box.addButton("Toch exporteren", QMessageBox.AcceptRole)
            box.addButton("Annuleren", QMessageBox.RejectRole)
            box.exec()
            if box.clickedButton() is not yes:
                return
        out = export_txt(self.prj)
        self.toast(f"{out.name} opgeslagen in Tekst", "Map openen", lambda: os.startfile(out.parent))
        self.update_status()

    # ------------------------------------------------------------ overig
    def open_folder(self):
        if self.prj:
            os.startfile(self.prj.folder)

    def settings(self):
        if SettingsDialog(self.s, self).exec():
            self.welcome.refresh()
            if self.prj:
                self.enqueue_discogs()
            self.update_status()

    def toast(self, text: str, action: str = "", callback=None):
        self.toast_w.show_message(text, action, callback)

    def update_status(self, msg: str | None = None):
        if msg is not None:
            self.st_msg.setText(msg)
        prj = self.prj
        if not prj:
            self.st_right.setText(f"versie {__version__}")
            return
        scanned, approved, total = prj.counts()
        q = self.worker.pending()
        if self.stack.currentIndex() == 3:
            self.st_right.setText(self.fields_tab.status_text())
        elif self.stack.currentIndex() == 2:
            exp = prj.text_file().name + " ✓" if prj.exported_at and prj.text_file().exists() else "wacht op goedkeuring"
            self.st_right.setText(f"OCR: {ocr.ENGINE_NAME}   ·   Goedgekeurd: {approved} van {scanned}   ·   "
                                  f"Export: {exp}   ·   Twijfelgrens: {self.s.ocr_threshold * 100:.0f}%")
        else:
            prof = self.s.naps2_profile if self.s.naps2_use_profile else "vaste instellingen"
            self.st_right.setText(f"NAPS2: {prof}   ·   Wachtrij: {q}   ·   Gescand: {scanned} van {total}   ·   "
                                  f"{prj.folder.parent}")
        if msg is None and not self.scan_tab.proc:
            self.st_msg.setText("Bezig met verwerken…" if q else "Klaar")

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.toast_w.isVisible():
            p = self.toast_w.parentWidget()
            self.toast_w.move((p.width() - self.toast_w.width()) // 2, p.height() - self.toast_w.height() - 40)

    def closeEvent(self, e):
        if self.fields_tab.save_timer.isActive():
            self.fields_tab.save_timer.stop()
            self.fields_tab.store_edits()
        if self.ocr_tab.save_timer.isActive():
            self.ocr_tab.save_timer.stop()
            self.ocr_tab.save()
        if self.prj:
            self.prj.save()
        self.worker.stop()
        self.worker.wait(3000)
        super().closeEvent(e)
