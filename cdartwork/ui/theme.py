"""Fluent 2-thema (licht), naar de kleuren en typografie van Windows 11."""
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication

BRAND = "#0F6CBD"
BRAND_HOVER = "#115EA3"
BRAND_PRESSED = "#0C3B5E"
BRAND_BG = "#EBF3FC"
BRAND_FG = "#0F548C"
OK = "#0E700E"
OK_BG = "#F1FAF1"
WARN = "#8A3707"
WARN_BG = "#FFF9F5"
DANGER = "#C50F1F"
DANGER_BG = "#FDF3F4"
INK = "#242424"
INK2 = "#424242"
MUTED = "#616161"
STROKE = "#D1D1D1"
DIVIDER = "#EBEBEB"
WINDOW = "#F3F3F3"
LAYER = "#FAFAFA"
CARD = "#FFFFFF"
STAGE = "#E6E8EB"  # neutrale ondergrond voor scans

# oude namen, voor code die ze nog gebruikt
ACCENT = BRAND
BG = WINDOW


def font_family() -> str:
    fams = set(QFontDatabase.families())
    for f in ("Segoe UI Variable Text", "Segoe UI Variable", "Segoe UI"):
        if f in fams:
            return f
    return QApplication.font().family()


QSS = f"""
QWidget {{ color: {INK}; font-size: 10.5pt; }}
QMainWindow, QDialog {{ background: {WINDOW}; }}
QWidget#layer {{ background: {LAYER}; border-top: 1px solid #E5E5E5; }}
QWidget#layerRounded {{ background: {LAYER}; border: 1px solid #E5E5E5; border-right: 0; border-bottom: 0;
  border-top-left-radius: 8px; }}
QWidget#nav {{ background: {WINDOW}; }}
QFrame#card {{ background: {CARD}; border: 1px solid #E8E8E8; border-radius: 8px; }}
QFrame#footer {{ background: {CARD}; border-top: 1px solid #E5E5E5; }}
QLabel#title {{ font-size: 20pt; font-weight: 600; }}
QLabel#subtitle {{ font-size: 14pt; font-weight: 600; }}
QLabel#h2 {{ font-size: 11.5pt; font-weight: 600; }}
QLabel#eyebrow {{ color: {BRAND}; font-weight: 600; font-size: 9.5pt; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#caption {{ color: {MUTED}; font-size: 9pt; }}
QPushButton {{ background: {CARD}; border: 1px solid {STROKE}; border-bottom-color: #C2C2C2; border-radius: 4px;
  padding: 5px 14px; min-height: 20px; }}
QPushButton:hover {{ background: #F5F5F5; }}
QPushButton:pressed {{ background: #EBEBEB; }}
QPushButton:disabled {{ color: #BDBDBD; border-color: #E0E0E0; background: #FAFAFA; }}
QPushButton#primary {{ background: {BRAND}; color: white; border: 1px solid {BRAND}; font-weight: 600; }}
QPushButton#primary:hover {{ background: {BRAND_HOVER}; border-color: {BRAND_HOVER}; }}
QPushButton#primary:pressed {{ background: {BRAND_PRESSED}; }}
QPushButton#primary:disabled {{ background: #E0E0E0; border-color: #E0E0E0; color: #A8A8A8; }}
QPushButton#big {{ background: {BRAND}; color: white; border: 0; border-radius: 8px; font-size: 15pt;
  font-weight: 600; padding: 18px; }}
QPushButton#big:hover {{ background: {BRAND_HOVER}; }}
QPushButton#big:disabled {{ background: #E0E0E0; color: #A8A8A8; }}
QPushButton#subtle {{ background: transparent; border: 0; color: {INK}; }}
QPushButton#subtle:hover {{ background: #EDEDED; }}
QPushButton#link {{ background: transparent; border: 0; color: {BRAND}; padding: 4px 6px; }}
QPushButton#link:hover {{ color: {BRAND_HOVER}; text-decoration: underline; }}
QPushButton#navItem {{ background: transparent; border: 0; border-radius: 4px; text-align: left; padding: 9px 12px; }}
QPushButton#navItem:hover {{ background: #EAEAEA; }}
QPushButton#navItem:checked {{ background: #EAEAEA; font-weight: 600; }}
QPushButton#chip {{ border-radius: 14px; padding: 4px 12px; }}
QPushButton#chip:checked {{ background: {BRAND_BG}; border-color: {BRAND}; color: {BRAND_FG}; }}
QPushButton#pack {{ border-radius: 4px; padding: 14px 6px; }}
QPushButton#pack:checked {{ background: {BRAND_BG}; border: 2px solid {BRAND}; color: {BRAND_FG}; font-weight: 600; }}
QPushButton#seg {{ border-radius: 0; border: 0; border-right: 1px solid {STROKE}; padding: 5px 14px; }}
QPushButton#seg:checked {{ background: {BRAND_BG}; color: {BRAND_FG}; font-weight: 600; }}
QFrame#segbox {{ background: {CARD}; border: 1px solid {STROKE}; border-radius: 4px; }}
QLineEdit, QComboBox {{ background: {CARD}; border: 1px solid {STROKE};
  border-bottom: 1px solid #8A8A8A; border-radius: 4px; padding: 5px 8px; min-height: 20px;
  selection-background-color: {BRAND}; }}
QLineEdit:focus, QComboBox:focus {{ border-bottom: 2px solid {BRAND}; }}
QComboBox::drop-down {{ border: 0; width: 24px; }}
QScrollArea#plain, QScrollArea#plain > QWidget > QWidget {{ background: transparent; }}
QComboBox QAbstractItemView {{ background: {CARD}; border: 1px solid {STROKE}; selection-background-color: {BRAND_BG};
  selection-color: {INK}; }}
QCheckBox {{ spacing: 8px; }}
QTableWidget {{ background: {CARD}; border: 1px solid #E8E8E8; border-radius: 8px; gridline-color: transparent;
  selection-background-color: {BRAND_BG}; selection-color: {INK}; outline: 0; }}
QTableWidget::item {{ border-bottom: 1px solid #F0F0F0; padding: 4px 8px; }}
QHeaderView::section {{ background: {CARD}; color: {MUTED}; border: 0; border-bottom: 1px solid {DIVIDER};
  padding: 8px; font-size: 9pt; }}
QListWidget {{ background: transparent; border: 0; outline: 0; }}
QListWidget::item {{ border-radius: 4px; padding: 0; margin: 1px 0; }}
QListWidget::item:selected {{ background: {BRAND_BG}; color: {INK}; }}
QListWidget::item:hover {{ background: #EDEDED; }}
QScrollArea {{ background: transparent; border: 0; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #C7C7C7; border-radius: 3px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #C7C7C7; border-radius: 3px; min-width: 30px; }}
QProgressBar {{ background: #E0E0E0; border: 0; border-radius: 2px; max-height: 4px; }}
QProgressBar::chunk {{ background: {BRAND}; border-radius: 2px; }}
QFrame#toast {{ background: #2B2B2B; border-radius: 6px; }}
QFrame#toast QLabel {{ color: white; }}
QFrame#toast QPushButton {{ background: transparent; color: #8EC1F0; border: 0; font-weight: 600; }}
QFrame#infobar {{ background: {BRAND_BG}; border-radius: 4px; }}
QFrame#infobar QLabel {{ color: {BRAND_FG}; }}
QFrame#okbar {{ background: {OK_BG}; border-radius: 4px; }}
QFrame#okbar QLabel {{ color: {OK}; }}
QFrame#warnbar {{ background: {WARN_BG}; border: 1px solid #F4D8C6; border-radius: 4px; }}
QFrame#warnbar QLabel {{ color: {WARN}; }}
QStatusBar {{ background: {WINDOW}; color: {MUTED}; }}
QStatusBar QLabel {{ color: {MUTED}; padding: 0 8px; }}
QToolTip {{ background: {CARD}; color: {INK}; border: 1px solid {STROKE}; padding: 4px; }}
QMenu {{ background: {CARD}; border: 1px solid {STROKE}; border-radius: 6px; padding: 4px; }}
QMenu::item {{ padding: 6px 24px 6px 12px; border-radius: 4px; }}
QMenu::item:selected {{ background: #F0F0F0; }}
QGroupBox {{ border: 1px solid #E8E8E8; border-radius: 8px; margin-top: 14px; padding: 12px; background: {CARD}; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; color: {INK}; font-weight: 600; }}
"""


def apply(app: QApplication) -> None:
    app.setStyle("Fusion")
    f = QFont(font_family())
    f.setPointSizeF(10.5)
    app.setFont(f)
    pal = QPalette()
    pal.setColor(QPalette.Window, QColor(WINDOW))
    pal.setColor(QPalette.WindowText, QColor(INK))
    pal.setColor(QPalette.Base, QColor(CARD))
    pal.setColor(QPalette.AlternateBase, QColor(LAYER))
    pal.setColor(QPalette.Text, QColor(INK))
    pal.setColor(QPalette.Button, QColor(CARD))
    pal.setColor(QPalette.ButtonText, QColor(INK))
    pal.setColor(QPalette.Highlight, QColor(BRAND))
    pal.setColor(QPalette.HighlightedText, QColor("white"))
    pal.setColor(QPalette.PlaceholderText, QColor("#707070"))
    pal.setColor(QPalette.ToolTipBase, QColor(CARD))
    pal.setColor(QPalette.ToolTipText, QColor(INK))
    app.setPalette(pal)
    app.setStyleSheet(QSS)
