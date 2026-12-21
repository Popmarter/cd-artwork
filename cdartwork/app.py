"""Start van de app."""
from __future__ import annotations

import sys


def main() -> int:
    if "--selftest" in sys.argv:
        from cdartwork.selftest import run
        i = sys.argv.index("--selftest")
        return run(sys.argv[i + 1] if len(sys.argv) > i + 1 else "selftest.json")

    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    from cdartwork.ui import theme
    from cdartwork.ui.main_window import MainWindow
    from cdartwork.resources import icon_path

    app = QApplication(sys.argv)
    app.setApplicationName("CD-Artwork-Scanner")
    app.setOrganizationName("CD-Artwork-Scanner")
    theme.apply(app)
    ic = icon_path()
    if ic:
        app.setWindowIcon(QIcon(str(ic)))
    w = MainWindow()
    w.show()
    return app.exec()
