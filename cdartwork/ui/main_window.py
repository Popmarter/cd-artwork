"""Hoofdvenster: de schermen (projecten, nieuw project, scannen, afronden) en de achtergrondwachtrij."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QFileDialog, QLabel, QMainWindow, QMessageBox, QStackedWidget

from cdartwork import pipeline
from cdartwork.config import Settings, can_write
from cdartwork.project import Project, Release
from cdartwork.ui.finish import FinishPage
from cdartwork.ui.home import Home
from cdartwork.ui.new_project import NewProjectPage
from cdartwork.ui.scan_page import ScanPage
from cdartwork.ui.widgets import Toast, Worker

HOME, NEW, SCAN, FINISH = 0, 1, 2, 3


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.s = Settings.load()
        self.prj: Project | None = None
        self.outputs: dict[str, dict[str, list[dict]]] = {}  # part_id -> {"flac": [...], "discogs": [...]}
        self.pending: dict[str, int] = {}
        self.last_delete: dict | None = None
        self.setWindowTitle("CD-Artwork-Scanner")
        self.resize(1360, 860)
        self.setMinimumSize(1100, 720)

        self.worker = Worker()
        self.worker.done.connect(self.on_job)
        self.worker.busy.connect(lambda n: self.update_status())
        self.worker.start()
        self.net = Worker()  # eigen wachtrij, zodat Discogs nooit op de beeldverwerking wacht
        self.net.done.connect(self.on_net)
        self.net.start()

        self.stack = QStackedWidget()
        self.home = Home(self)
        self.new_page = NewProjectPage(self)
        self.scan_page = ScanPage(self)
        self.finish_page = FinishPage(self)
        for w in (self.home, self.new_page, self.scan_page, self.finish_page):
            self.stack.addWidget(w)
        self.setCentralWidget(self.stack)
        self.toast_w = Toast(self.stack)

        sb = self.statusBar()
        self.st_msg = QLabel("")
        self.st_right = QLabel("")
        sb.addWidget(self.st_msg, 1)
        sb.addPermanentWidget(self.st_right)
        QShortcut(QKeySequence("Ctrl+N"), self, activated=self.new_project)
        QShortcut(QKeySequence("Ctrl+O"), self, activated=self.open_project_dialog)
        self.show_home()

    # ------------------------------------------------------------ schermen
    def show_home(self, page: int = 0):
        self.stack.setCurrentIndex(HOME)
        self.home.show_page(page)
        self.update_status()

    def new_project(self):
        if not self.ensure_archive_root():
            return
        self.new_page.reset()
        self.stack.setCurrentIndex(NEW)
        self.update_status()

    def show_scan(self, pid: str | None = None):
        if not self.prj:
            return
        self.stack.setCurrentIndex(SCAN)
        self.scan_page.refresh(pid)
        self.scan_page.setFocus()
        self.update_status()

    def show_finish(self):
        if not self.prj:
            return
        self.stack.setCurrentIndex(FINISH)
        self.finish_page.refresh()
        self.update_status()

    # ------------------------------------------------------------ projecten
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
                "Kies een map daarbuiten, of sta CD-Artwork-Scanner en NAPS2 toe via Windows-beveiliging → Virus- en "
                "bedreigingsbeveiliging → Ransomwarebeveiliging → Een app toestaan via Beveiligde mappen.")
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

    def create_project(self, release: Release, parts):
        try:
            prj = Project.create(Path(self.s.archive_root), release, parts)
        except OSError as e:
            QMessageBox.warning(self, "Nieuw project", f"Kon de projectmap niet maken:\n{e}")
            return
        self.open_project(prj.folder, prj, page=SCAN)

    def open_project_dialog(self):
        start = self.s.archive_root if Path(self.s.archive_root).exists() else str(Path.home())
        d = QFileDialog.getExistingDirectory(self, "Projectmap openen", start)
        if d:
            if not (Path(d) / "project.json").exists():
                QMessageBox.information(self, "Project openen", "Deze map bevat geen project.json van CD-Artwork-Scanner.")
                return
            self.open_project(Path(d))

    def load(self, folder: Path, prj: Project | None = None) -> bool:
        if self.prj and prj is None and self.prj.folder == Path(folder):
            return True
        try:
            self.prj = prj or Project.load(folder)
        except (OSError, ValueError, KeyError) as e:
            QMessageBox.warning(self, "Project openen", f"Kon het project niet openen:\n{e}")
            return False
        self.outputs = {}
        self.last_delete = None
        self.s.add_recent(str(self.prj.folder))
        self.s.save()
        # ontbrekende archiefversies aanvullen (bijvoorbeeld na een crash)
        for p in self.prj.parts:
            st = self.prj.state(p)
            if st.status in ("review", "ok") and not self.prj.archive(p).exists() and self.prj.original(p).exists():
                self.enqueue_process(p, keep_approved=True)
        self.enqueue_outputs()
        return True

    def open_project(self, folder: Path, prj: Project | None = None, page: int | None = None):
        if not self.load(folder, prj):
            return
        if page is None:
            page = FINISH if self.prj.finished else SCAN
        self.show_finish() if page == FINISH else self.show_scan()

    def reprocess_project(self, folder: Path):
        """Alle standaardacties opnieuw op de originelen; goedgekeurde onderdelen blijven goedgekeurd."""
        if not self.load(folder):
            return
        n = 0
        for p in self.prj.parts:
            if self.prj.original(p).exists() and self.prj.state(p).status in ("review", "ok", "error"):
                self.enqueue_process(p, keep_approved=True)
                n += 1
        self.enqueue_outputs(force=True)
        self.prj.add_log(f"Opnieuw verwerken: {n} onderdelen")
        self.prj.save()
        self.show_finish()
        self.toast(f"{n} onderdelen worden opnieuw verwerkt" if n else "Er is nog niets gescand om te verwerken")

    # ------------------------------------------------------------ wachtrij
    def _track(self, pid: str, delta: int):
        self.pending[pid] = self.pending.get(pid, 0) + delta
        if self.pending[pid] <= 0:
            self.pending.pop(pid, None)

    def is_pending(self, pid: str) -> bool:
        return pid in self.pending

    def enqueue_process(self, part, keep_approved: bool = False):
        prj, s = self.prj, self.s
        if not keep_approved:
            prj.state(part).status = "processing"
        self._track(part.id, 1)
        self.worker.submit("process", part.id, lambda: pipeline.process_part(prj, part, s, keep_approved))

    def enqueue_outputs(self, force: bool = False):
        prj, s = self.prj, self.s
        self.worker.submit("outputs", "", lambda: (prj, pipeline.rebuild_outputs(prj, s, force)))

    def on_net(self, kind: str, key: str, res, err: str):
        if kind == "collection":
            self.new_page.on_synced(key, res, err)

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
            self.enqueue_outputs()
            prj.save()
        elif kind == "outputs":
            if err:
                self.toast(f"FLAC-tags en Discogs: {err}")
            elif res and res[0] is prj:
                m: dict[str, dict[str, list[dict]]] = {}
                for key in ("flac", "discogs"):
                    for info in res[1][key]:
                        m.setdefault(info["part"], {}).setdefault(key, []).append(info)
                self.outputs = m
        idx = self.stack.currentIndex()
        if idx == SCAN and (kind == "outputs" or part):
            cur = self.scan_page.current_part()
            self.scan_page.refresh(cur.id if cur else None)
        elif idx == FINISH and kind == "outputs":
            self.finish_page.refresh()
        self.update_status()

    # ------------------------------------------------------------ onderdelen
    def delete_part(self, part):
        undo = self.prj.delete(part)
        self.last_delete = undo
        self.scan_page.refresh()
        self.enqueue_outputs()
        self.toast(f"{part.label} verwijderd" + (" · bestanden naar _verwijderd" if undo["moved"] else ""),
                   "Ongedaan maken", self.undo_delete)

    def undo_delete(self):
        if not self.last_delete or not self.prj:
            return
        part = self.prj.undo_delete(self.last_delete)
        self.last_delete = None
        self.scan_page.refresh(part.id)
        self.enqueue_outputs()
        self.toast(f"{part.label} teruggezet")

    # ------------------------------------------------------------ overig
    def toast(self, text: str, action: str = "", callback=None):
        self.toast_w.show_message(text, action, callback)

    def update_status(self, msg: str | None = None):
        q = self.worker.pending()
        if msg is not None:
            self.st_msg.setText(msg)
        elif not self.scan_page.proc:
            self.st_msg.setText("Bezig met verwerken…" if q else "Klaar")
        prj = self.prj
        if prj and self.stack.currentIndex() in (SCAN, FINISH):
            ok, _done, total = prj.counts()
            prof = self.s.naps2_profile if self.s.naps2_use_profile else "vaste instellingen"
            self.st_right.setText(f"NAPS2: {prof}   ·   Wachtrij: {q}   ·   Goedgekeurd: {ok} van {total}")
        else:
            self.st_right.setText(f"Archief: {self.s.archive_root}")

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.toast_w.isVisible():
            p = self.toast_w.parentWidget()
            self.toast_w.move((p.width() - self.toast_w.width()) // 2, p.height() - self.toast_w.height() - 40)

    def closeEvent(self, e):
        if self.prj:
            self.prj.save()
        self.worker.stop()
        self.net.stop()
        self.worker.wait(3000)
        self.net.wait(3000)
        super().closeEvent(e)
