"""Donker thema, zodat de kleuren van het artwork niet worden beïnvloed."""
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

ACCENT = "#ff4b2b"
OK = "#1f9d63"
WARN = "#f0a400"
BG = "#17191d"
BG2 = "#202328"
BG3 = "#2a2e35"
INK = "#e9eaed"
MUTED = "#9097a3"
STAGE = "#0c0d0f"

QSS = f"""
* {{ font-family: "Segoe UI", sans-serif; font-size: 10pt; color: {INK}; }}
QMainWindow, QDialog {{ background: {BG}; }}
QWidget#topbar {{ background: #111316; border-bottom: 1px solid #000; }}
QWidget#side, QWidget#insp, QWidget#editor {{ background: {BG2}; }}
QWidget#stage {{ background: {STAGE}; }}
QLabel#muted, QLabel[muted="true"] {{ color: {MUTED}; }}
QLabel#h1 {{ font-size: 13pt; font-weight: 700; }}
QLabel#logo {{ font-size: 12pt; font-weight: 800; }}
QPushButton {{ background: {BG3}; border: 1px solid #3a3f48; border-radius: 8px; padding: 8px 14px; min-height: 22px; }}
QPushButton:hover {{ border-color: #5a606b; }}
QPushButton:disabled {{ color: #5d636e; border-color: #2c3036; }}
QPushButton#primary {{ background: {ACCENT}; border: 0; color: white; font-weight: 700; font-size: 11pt; min-height: 30px; }}
QPushButton#primary:hover {{ background: #ff6247; }}
QPushButton#primary:disabled {{ background: #6b2f24; color: #d9a79c; }}
QPushButton#approved {{ background: {OK}; border: 0; color: white; font-weight: 700; min-height: 30px; }}
QPushButton#seg {{ background: transparent; border: 0; border-radius: 6px; padding: 6px 12px; color: {MUTED}; }}
QPushButton#seg:checked {{ background: {BG3}; color: white; }}
QPushButton#tab {{ background: transparent; border: 0; border-radius: 7px; padding: 7px 16px; color: {MUTED}; font-weight: 600; }}
QPushButton#tab:checked {{ background: {BG3}; color: white; }}
QPushButton#ghost {{ background: transparent; border: 1px dashed #3d424b; color: {MUTED}; }}
QPushButton#ghost:hover {{ color: white; border-color: #666; }}
QPushButton#sugg {{ font-family: Consolas, monospace; padding: 6px 10px; }}
QPushButton#sugg:hover {{ border-color: {WARN}; }}
QToolButton {{ background: transparent; border: 0; border-radius: 6px; padding: 4px; }}
QToolButton:hover {{ background: #3a1f1b; }}
QFrame#segbox {{ background: {BG2}; border-radius: 8px; }}
QListWidget {{ background: transparent; border: 0; outline: 0; }}
QListWidget::item {{ border-radius: 8px; margin: 1px 0; }}
QListWidget::item:selected {{ background: {BG3}; }}
QListWidget::item:hover {{ background: #262a30; }}
QPlainTextEdit, QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
  background: #15171b; border: 1px solid #33373f; border-radius: 6px; padding: 5px; selection-background-color: #3b4f7a; }}
QPlainTextEdit {{ font-family: Consolas, "Cascadia Mono", monospace; font-size: 11pt; padding: 10px; }}
QComboBox QAbstractItemView {{ background: {BG2}; selection-background-color: {BG3}; }}
QCheckBox::indicator {{ width: 16px; height: 16px; }}
QStatusBar {{ background: #111316; color: {MUTED}; border-top: 1px solid #000; }}
QStatusBar QLabel {{ color: {MUTED}; padding: 0 8px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: #3a3f48; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QFrame#toast {{ background: white; border-radius: 8px; }}
QFrame#toast QLabel {{ color: #111; }}
QFrame#toast QPushButton {{ background: #eee; color: #111; border: 0; padding: 4px 10px; }}
QFrame#card {{ background: {BG2}; border: 1px solid #2c3036; border-radius: 12px; }}
QGroupBox {{ border: 1px solid #2c3036; border-radius: 8px; margin-top: 14px; padding-top: 8px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; color: {MUTED}; }}
"""


def apply(app: QApplication) -> None:
    app.setStyle("Fusion")
    pal = QPalette()
    pal.setColor(QPalette.Window, QColor(BG))
    pal.setColor(QPalette.WindowText, QColor(INK))
    pal.setColor(QPalette.Base, QColor("#15171b"))
    pal.setColor(QPalette.AlternateBase, QColor(BG2))
    pal.setColor(QPalette.Text, QColor(INK))
    pal.setColor(QPalette.Button, QColor(BG3))
    pal.setColor(QPalette.ButtonText, QColor(INK))
    pal.setColor(QPalette.Highlight, QColor("#3b4f7a"))
    pal.setColor(QPalette.HighlightedText, QColor("white"))
    pal.setColor(QPalette.ToolTipBase, QColor(BG2))
    pal.setColor(QPalette.ToolTipText, QColor(INK))
    app.setPalette(pal)
    app.setStyleSheet(QSS)
