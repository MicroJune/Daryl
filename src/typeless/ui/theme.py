"""Dark theme constants and QSS style helpers for TypeLess."""
from __future__ import annotations

from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QApplication

# Apple-style dark palette
BG = "#1c1c1e"
SURFACE = "#2c2c2e"
BORDER = "#3a3a3c"
TEXT = "#ffffff"
SECONDARY = "#8e8e93"
BLUE = "#0a84ff"
BLUE_HOVER = "#3a9eff"
RED = "#ff453a"
RED_HOVER = "#ff6961"
GREEN = "#30d158"
AMBER = "#ff9f0a"

FONT_FAMILY = "Segoe UI"


def make_font(size: int = 12, bold: bool = False) -> QFont:
    f = QFont(FONT_FAMILY, size)
    if bold:
        f.setWeight(QFont.Weight.Bold)
    return f


# ── Pre-built style strings ────────────────────────────────────────── #

def _btn(bg: str, fg: str, hover: str, radius: int = 14, border: str = "none") -> str:
    return (
        f"QPushButton {{ background: {bg}; color: {fg};"
        f" border: {border}; border-radius: {radius}px; }}"
        f"QPushButton:hover {{ background: {hover}; }}"
        f"QPushButton:disabled {{ background: {BORDER}; color: {SECONDARY}; border: none; }}"
    )


PRIMARY_BTN = _btn(BLUE, TEXT, BLUE_HOVER)
DANGER_BTN = _btn(RED, TEXT, RED_HOVER)
GHOST_BTN = _btn("transparent", SECONDARY, SURFACE, border=f"1px solid {BORDER}")
ICON_BTN = _btn("transparent", SECONDARY, SURFACE, radius=11, border=f"1px solid {BORDER}")

CARD_STYLE = (
    f"QFrame {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 12px; }}"
    f" QLabel {{ background: transparent; border: none; }}"
)

TEXTBOX_STYLE = (
    f"QTextEdit {{ background: {SURFACE}; border: 1px solid {BORDER};"
    f" border-radius: 10px; color: {TEXT}; padding: 4px; }}"
)

ENTRY_STYLE = (
    f"QLineEdit {{ background: {BG}; border: 1px solid {BORDER};"
    f" border-radius: 6px; color: {TEXT}; padding: 4px 8px; }}"
    f"QLineEdit:focus {{ border-color: {BLUE}; }}"
)


def status_dot_style(text: str) -> str:
    """Return the QSS color style for the status indicator dot."""
    tl = text.lower()
    if "recording" in tl:
        color = RED
    elif any(kw in tl for kw in ("process", "inject", "prepar", "loading",
                                  "press", "reserved", "polish", "translat")):
        color = AMBER
    elif "fail" in tl or "error" in tl or "unavailable" in tl or "no target" in tl:
        color = RED
    elif "ready" in tl:
        color = GREEN
    else:
        color = SECONDARY
    return f"color: {color}; background: transparent;"


def apply(app: QApplication) -> None:
    """Apply the global dark stylesheet and default font to the app."""
    app.setStyleSheet(
        f"QWidget {{ background: {BG}; color: {TEXT};"
        f" font-family: \"{FONT_FAMILY}\"; font-size: 12px; }}"
        f"QToolTip {{ background: {SURFACE}; color: {TEXT};"
        f" border: 1px solid {BORDER}; padding: 4px; }}"
        f"QScrollBar:vertical {{ background: {SURFACE}; width: 6px; border-radius: 3px; }}"
        f"QScrollBar::handle:vertical {{ background: {BORDER}; border-radius: 3px; min-height: 20px; }}"
        f"QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}"
    )
    app.setFont(make_font(12))
