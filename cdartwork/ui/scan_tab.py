"""Deel 1: scannen via NAPS2, nabewerking volgen, onderdelen beheren."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QProcess, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QButtonGroup, QFileDialog, QFormLayout, QFrame, QHBoxLayout, QLabel, QListWidget,
                               QListWidgetItem, QMenu, QMessageBox, QPushButton, QVBoxLayout, QWidget)

from cdartwork import naps2
from cdartwork.parts import extra, missing, next_spread, position_for
from cdartwork.ui.dialogs import CropDialog, ProfileDialog
from cdartwork.ui.widgets import ImageView, PartRow, load_image, thumb_icon

if TYPE_CHECKING:
    from cdartwork.ui.main_window import MainWindow


def _seg(texts: list[str]) -> tuple[QFrame, QButtonGroup, list[QPushButton]]:
    box = QFrame(objectName="segbox")
    lay = QHBoxLayout(box)
    lay.setContentsMargins(2, 2, 2, 2)
    lay.setSpacing(2)
    grp = QButtonGroup(box)
    btns = []
    for i, t in enumerate(texts):
        b = QPushButton(t, objectName="seg", checkable=True)
        grp.addButton(b, i)
        lay.addWidget(b)
        btns.append(b)
    btns[1 if len(btns) > 1 else 0].setChecked(True)
    return box, grp, btns


class ScanTab(QWidget):
    def __init__(self, main: "MainWindow"):
        super().__init__()
        self.main = main
        self.view_mode = 1  # 0 origineel, 1 verwerkt, 2 discogs
        self.proc: QProcess | None = None
        self.scan_part_id = ""
        self.scan_output = ""
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---- links: onderdelen
        side = QWidget(objectName="side")
        side.setFixedWidth(270)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(10, 12, 10, 12)
        head = QHBoxLayout()
        t = QLabel("Onderdelen")
        t.setStyleSheet("color:#9097a3;")
        self.count = QLabel("")
        self.count.setStyleSheet("color:#9097a3;")
        head.addWidget(t)
        head.addStretch(1)
        head.addWidget(self.count)
        sl.addLayout(head)
        self.list = QListWidget()
        self.list.currentRowChanged.connect(self.on_row)
        sl.addWidget(self.list, 1)
        add = QPushButton("+ Onderdeel toevoegen", objectName="ghost")
        self.add_menu = QMenu(add)
        self.add_menu.aboutToShow.connect(self.build_add_menu)
        self.build_add_menu()
        add.setMenu(self.add_menu)
        sl.addWidget(add)
        root.addWidget(side)

        # ---- midden: weergave
        stage = QWidget(objectName="stage")
        st = QVBoxLayout(stage)
        st.setContentsMargins(0, 0, 0, 0)
        bar = QHBoxLayout()
        bar.setContentsMargins(12, 8, 12, 8)
        segbox, self.seg, _ = _seg(["Origineel", "Verwerkt", "Discogs"])
        self.seg.idClicked.connect(self.set_view)
        bar.addWidget(segbox)
        bar.addStretch(1)
        self.view_info = QLabel("")
        self.view_info.setStyleSheet("color:#9097a3;")
        bar.addWidget(self.view_info)
        st.addLayout(bar)
        self.view = ImageView()
        st.addWidget(self.view, 1)
        root.addWidget(stage, 1)

        # ---- rechts: inspector
        insp = QWidget(objectName="insp")
        insp.setFixedWidth(290)
        il = QVBoxLayout(insp)
        il.setContentsMargins(14, 14, 14, 14)
        il.setSpacing(10)
        lab = QLabel("Huidig onderdeel")
        lab.setStyleSheet("color:#9097a3;")
        il.addWidget(lab)
        self.pname = QLabel("", objectName="h1")
        self.pname.setWordWrap(True)
        il.addWidget(self.pname)
        self.form = QFormLayout()
        self.form.setLabelAlignment(Qt.AlignLeft)
        il.addLayout(self.form)
        self.checks = QLabel("")
        self.checks.setWordWrap(True)
        self.checks.setTextFormat(Qt.RichText)
        il.addWidget(self.checks)
        il.addStretch(1)
        self.accept_btn = QPushButton("Akkoord   A", objectName="approved")
        self.accept_btn.setToolTip("Je hebt de scan bekeken en hij is goed: de waarschuwingen vervallen en het onderdeel wordt groen")
        self.accept_btn.clicked.connect(self.accept_check)
        il.addWidget(self.accept_btn)
        self.crop_btn = QPushButton("Kader aanpassen…")
        self.crop_btn.clicked.connect(self.adjust_crop)
        il.addWidget(self.crop_btn)
        self.import_btn = QPushButton("Bestaande scan importeren…")
        self.import_btn.setToolTip("Een eerder gemaakt bestand via NAPS2 als origineel opslaan")
        self.import_btn.clicked.connect(self.import_file)
        il.addWidget(self.import_btn)
        self.scan_btn = QPushButton("Scannen   F5", objectName="primary")
        self.scan_btn.clicked.connect(self.scan)
        il.addWidget(self.scan_btn)
        row = QHBoxLayout()
        self.rescan_btn = QPushButton("Opnieuw  R")
        self.rescan_btn.clicked.connect(self.rescan)
        nxt = QPushButton("Volgende  →")
        nxt.clicked.connect(lambda: self.select(self.list.currentRow() + 1))
        row.addWidget(self.rescan_btn)
        row.addWidget(nxt)
        il.addLayout(row)
        root.addWidget(insp)

        # sneltoetsen, alleen actief in dit tabblad
        def sc(key, fn):
            s = QShortcut(QKeySequence(key), self)
            s.setContext(Qt.WidgetWithChildrenShortcut)
            s.activated.connect(fn)
        sc("F5", self.scan)
        sc("R", self.rescan)
        sc("Right", lambda: self.select(self.list.currentRow() + 1))
        sc("Left", lambda: self.select(self.list.currentRow() - 1))
        sc("1", lambda: self.set_view(0))
        sc("2", lambda: self.set_view(1))
        sc("3", lambda: self.set_view(2))
        sc("A", self.accept_check)
        sc("Delete", lambda: self.ask_delete(self.current_id()))
        sc("Ctrl+Z", self.main.undo_delete)

    # ------------------------------------------------------------ lijst
    @property
    def prj(self):
        return self.main.prj

    def current_id(self) -> str:
        it = self.list.currentItem()
        return it.data(Qt.UserRole) if it else ""

    def current_part(self):
        return self.prj.part_by_id(self.current_id()) if self.prj else None

    def refresh(self, keep: str | None = None):
        prj = self.prj
        if not prj:
            return
        keep = keep or self.current_id()
        self.list.blockSignals(True)
        self.list.clear()
        sel = 0
        for i, p in enumerate(prj.parts):
            st = prj.state(p)
            icon = thumb_icon(prj.archive(p)) if st.status in ("ok", "check") else thumb_icon(Path("-"))
            row = PartRow(p.id, p.label, st.status, icon, st.ocr_status)
            row.delete_clicked.connect(self.ask_delete)
            it = QListWidgetItem()
            it.setData(Qt.UserRole, p.id)
            it.setSizeHint(row.sizeHint())
            self.list.addItem(it)
            self.list.setItemWidget(it, row)
            if p.id == keep:
                sel = i
        self.list.blockSignals(False)
        scanned, _, total = prj.counts()
        self.count.setText(f"{scanned}/{total}")
        if prj.parts:
            self.list.setCurrentRow(sel)
            self.show_current()

    def select(self, i: int):
        n = self.list.count()
        if n:
            self.list.setCurrentRow(i % n)

    def on_row(self, _row: int):
        self.show_current()

    def set_view(self, mode: int):
        self.view_mode = mode
        self.seg.button(mode).setChecked(True)
        self.show_current()

    # ------------------------------------------------------------ weergave
    def show_current(self):
        p = self.current_part()
        while self.form.rowCount():
            self.form.removeRow(0)
        if not p:
            self.view.set_image(None, "")
            return
        prj, st, s = self.prj, self.prj.state(p), self.main.s
        self.pname.setText(p.label)
        busy = st.status in ("scanning", "processing")
        self.scan_btn.setText("Bezig…" if busy else ("Volgende scannen   F5" if st.status in ("ok", "check") else "Scannen   F5"))
        self.scan_btn.setEnabled(self.proc is None)
        self.rescan_btn.setEnabled(self.proc is None and st.status in ("ok", "check", "error"))
        self.crop_btn.setEnabled(st.status in ("ok", "check") and prj.original(p).exists())
        self.accept_btn.setVisible(st.status == "check")
        self.import_btn.setEnabled(self.proc is None and not busy)

        def add(k, v):
            a, b = QLabel(k), QLabel(v)
            a.setStyleSheet("color:#9097a3;")
            b.setStyleSheet("font-family:Consolas,monospace;")
            b.setAlignment(Qt.AlignRight)
            self.form.addRow(a, b)

        add("Bestand", f"{st.base}.tif")
        if st.status in ("ok", "check"):
            add("Hoek", f"{st.angle:+.2f}°" + (" (handmatig)" if st.override else ""))
            add("Archief", f"{st.size_px[0]} × {st.size_px[1]} px")
            add("Formaat", f"{st.size_mm[0]:.1f} × {st.size_mm[1]:.1f} mm")
            add("Rand", f"{s.border_px} px wit")
            for info in self.main.discogs_map.get(p.id, []):
                add("Discogs", f"{info['size'][0]} × {info['size'][1]} · {info['bytes'] // 1000} KB")
        else:
            add("Profiel", s.naps2_profile if s.naps2_use_profile else "vaste instellingen")
            add("Resolutie", "600 dpi")
            add("Kleur", "24-bit")
        ok = '<span style="color:#1f9d63">✓</span>'
        warn = '<span style="color:#f0a400">!</span>'
        lines = []
        if st.status in ("ok", "check"):
            if st.checked:
                lines += [f'{ok} <span style="color:#9097a3">{w} (akkoord)</span>' for w in st.warnings]
            else:
                lines += [f"{warn} {w}" for w in st.warnings]
            lines += [f"{ok} Rechtgezet en bijgesneden, {s.border_px} px rand"]
            if self.main.discogs_map.get(p.id):
                lines.append(f"{ok} Discogs-JPEG gemaakt")
            if st.ocr_status in ("review", "read"):
                lines.append(f"{ok} Tekst gelezen, nog controleren")
            elif st.ocr_status == "approved":
                lines.append(f"{ok} Tekst goedgekeurd")
        elif st.status == "error":
            lines.append(f'<span style="color:#ff6b6b">Fout: {st.error}</span>')
        self.checks.setText("<br>".join(lines))

        if st.status in ("todo", "scanning", "error") or (st.status == "processing" and self.view_mode != 0):
            msg = {
                "scanning": f"Scannen met {s.naps2_profile if s.naps2_use_profile else 'vaste instellingen'}…",
                "processing": "Rechtzetten en bijsnijden…",
            }.get(st.status, f"Leg {p.label.lower()} met de bedrukte kant op de glasplaat, tegen de hoek linksboven. "
                              "Zwart karton erop, klep dicht, druk op F5.")
            self.view.set_image(None, msg)
            self.view_info.setText("Glasplaat · 260 × 160 mm")
            return
        if self.view_mode == 0:
            img = load_image(prj.original(p))
            self.view_info.setText("Origineel · onbewerkt")
        elif self.view_mode == 2:
            infos = self.main.discogs_map.get(p.id, [])
            imgs = [load_image(prj.folder / "Discogs" / i["file"]) for i in infos]
            imgs = [i for i in imgs if i is not None]
            img = imgs[0] if len(imgs) == 1 else (_side_by_side(imgs) if imgs else None)
            names = " + ".join(i["file"] for i in infos)
            self.view_info.setText(f"Discogs · {names}" if infos else "Discogs-versie wordt gemaakt…")
        else:
            img = load_image(prj.archive(p))
            self.view_info.setText(f"Archief · {st.dpi:.0f} dpi")
        self.view.set_image(img, "Afbeelding wordt geladen…" if img is None else "")

    # ------------------------------------------------------------ scannen
    def _check_naps2(self) -> bool:
        s = self.main.s
        if not Path(s.naps2_console).is_file():
            QMessageBox.warning(self, "NAPS2 niet gevonden",
                                f"NAPS2.Console.exe is niet gevonden op:\n{s.naps2_console}\n\n"
                                "Installeer NAPS2 (naps2.com) of kies het juiste pad bij Instellingen.")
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
        if st.status in ("ok", "check"):
            nxt = next((i for i, q in enumerate(self.prj.parts) if self.prj.state(q).status == "todo"), None)
            if nxt is None:
                self.main.toast("Alle onderdelen zijn gescand")
                return
            self.select(nxt)
            p = self.current_part()
        self._run_naps2(p, None)

    def rescan(self):
        p = self.current_part()
        if not p or self.proc is not None:
            return
        st = self.prj.state(p)
        if st.status in ("ok", "check", "error"):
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
        st = self.prj.state(p)
        if st.status in ("ok", "check", "error"):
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
            args = naps2.scan_args(out, s.naps2_profile, s.naps2_use_profile)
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
        part = self.prj.part_by_id(self.scan_part_id)
        if not part:
            return
        st = self.prj.state(part)
        out = self.prj.original(part)
        if code == 0 and out.exists() and out.stat().st_size > 0:
            st.status = "processing"
            self.prj.add_log(f"Gescand: {part.label}")
            self.prj.save()
            self.main.enqueue_process(part)
            self.main.toast(f"{part.label} gescand, wordt verwerkt")
        else:
            msg =self.scan_output.strip().splitlines()[-1] if self.scan_output.strip() else "geen scan ontvangen"
            st.status, st.error = "error", msg
            self.prj.add_log(f"Scan mislukt: {part.label}: {msg}")
            self.prj.save()
            self.main.toast(f"Scan mislukt: {msg}")
        self.refresh(part.id)
        self.main.update_status()

    # ------------------------------------------------------------ akkoord
    def accept_check(self):
        p = self.current_part()
        if not p:
            return
        st = self.prj.state(p)
        if st.status != "check":
            return
        st.status = "ok"
        st.checked = True
        self.prj.add_log(f"Akkoord na controle: {p.label} ({'; '.join(st.warnings)})")
        self.prj.save()
        self.refresh(p.id)
        self.main.update_status()

    # ------------------------------------------------------------ kader
    def adjust_crop(self):
        p = self.current_part()
        if not p:
            return
        st = self.prj.state(p)
        dlg = CropDialog(self.prj.original(p), st.override, self, expected_mm=p.expected_mm, quarter=st.quarter)
        r = dlg.exec()
        if r == 0:
            return
        st.override = dlg.result_override if r == 1 else None
        st.status = "processing"
        self.prj.add_log(f"Kader {'handmatig aangepast' if st.override else 'weer automatisch'}: {p.label}")
        self.prj.save()
        self.main.enqueue_process(p, reread=False)
        self.refresh(p.id)

    # ------------------------------------------------------------ onderdelen
    def build_add_menu(self):
        menu = self.add_menu
        menu.clear()
        menu.addAction("Bookletspread (volgende pagina's)", lambda: self.add_part("spread"))
        menu.addAction("Rug (los gescand, bv. digipak)", lambda: self.add_part("spine"))
        menu.addAction("Obi-strip", lambda: self.add_part("obi"))
        menu.addAction("Sticker", lambda: self.add_part("sticker"))
        menu.addAction("Overig", lambda: self.add_part("other"))
        gone = missing(self.prj.parts) if self.prj else []
        if gone:
            menu.addSection("Ontbreekt of verwijderd")
            for p in gone:
                menu.addAction(p.label, lambda p=p: self.add_missing(p))

    def add_missing(self, part):
        if not self.prj:
            return
        self.prj.insert(part, position_for(part, self.prj.parts))
        self.refresh(part.id)
        self.main.toast(f"{part.label} teruggezet, klaar om te scannen")
        self.main.after_parts_changed()

    def add_part(self, kind: str):
        if not self.prj:
            return
        if kind == "spread":
            part, pos = next_spread(self.prj.parts)
        else:
            part, pos = extra(kind, self.prj.parts), len(self.prj.parts)
        self.prj.insert(part, pos)
        self.refresh(part.id)
        self.main.toast(f"{part.label} toegevoegd")
        self.main.after_parts_changed()

    def ask_delete(self, pid: str):
        p = self.prj.part_by_id(pid) if self.prj else None
        if not p:
            return
        st = self.prj.state(p)
        if st.status in ("scanning", "processing") or self.main.is_pending(pid) or (self.proc and self.scan_part_id == pid):
            self.main.toast("Wacht tot de scan en verwerking klaar zijn")
            return
        if len(self.prj.parts) < 2:
            self.main.toast("Minstens één onderdeel is nodig")
            return
        if st.status != "todo":
            box = QMessageBox(self)
            box.setWindowTitle("Onderdeel verwijderen")
            box.setText(f"{p.label} verwijderen?")
            box.setInformativeText("Dit onderdeel is al gescand. Het origineel, de archiefversie, de Discogs-JPEG en de "
                                   "OCR-tekst gaan naar de map _verwijderd. Met Ctrl+Z zet je het terug.")
            yes = box.addButton("Verwijderen", QMessageBox.DestructiveRole)
            cancel = box.addButton("Annuleren", QMessageBox.RejectRole)
            box.setDefaultButton(cancel)
            box.exec()
            if box.clickedButton() is not yes:
                return
        self.main.delete_part(p)


def _side_by_side(imgs):
    """Losse Discogs-pagina's naast elkaar tonen, met een donkere tussenruimte zodat je de witte randen ziet."""
    from PySide6.QtGui import QColor, QImage, QPainter
    gap = 24
    h = max(i.height() for i in imgs)
    w = sum(i.width() for i in imgs) + gap * (len(imgs) - 1)
    out = QImage(w, h, QImage.Format_RGB32)
    out.fill(QColor("#0d0f12"))
    p = QPainter(out)
    x = 0
    for i in imgs:
        p.drawImage(x, (h - i.height()) // 2, i)
        x += i.width() + gap
    p.end()
    return out
