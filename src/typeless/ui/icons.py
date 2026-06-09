"""SVG icon factory — renders named icons as QIcon at any pixel size and color.

All icons use a 24×24 viewBox (Feather Icons visual language: 2px stroke, round caps).
Fill-mode icons (stop) are the only filled shapes; everything else is stroked.

Adding a new icon
-----------------
1. Add an entry to ``_ICONS``: ``"name": (svg_elements, _STROKE | _FILL)``
2. Call ``icons.get("name", color, size)`` wherever needed.
"""
from __future__ import annotations

from PyQt6.QtCore import QByteArray, QRectF, Qt
from PyQt6.QtGui import QIcon, QPainter, QPixmap
from PyQt6.QtSvg import QSvgRenderer

_STROKE = "stroke"
_FILL = "fill"

# ── Icon definitions (24×24 viewBox) ──────────────────────────────────── #

_ICONS: dict[str, tuple[str, str]] = {
    # Microphone — record idle state
    "mic": (
        '<path d="M12 2a3.5 3.5 0 0 0-3.5 3.5v6a3.5 3.5 0 0 0 7 0v-6A3.5 3.5 0 0 0 12 2z"/>'
        '<path d="M19 11v1a7 7 0 0 1-14 0v-1"/>'
        '<line x1="12" y1="18" x2="12" y2="22"/>'
        '<line x1="8" y1="22" x2="16" y2="22"/>',
        _STROKE,
    ),
    # Filled square — recording active / stop
    "stop": (
        '<rect x="5" y="5" width="14" height="14" rx="3"/>',
        _FILL,
    ),
    # Two diagonal arrows pointing outward from center → corners (Feather maximize-2)
    "expand": (
        '<polyline points="15,3 21,3 21,9"/>'
        '<line x1="10" y1="14" x2="21" y2="3"/>'
        '<polyline points="9,21 3,21 3,15"/>'
        '<line x1="14" y1="10" x2="3" y2="21"/>',
        _STROKE,
    ),
    # Two diagonal arrows pointing inward from corners → center (Feather minimize-2)
    "compact": (
        '<polyline points="4,14 10,14 10,20"/>'
        '<line x1="10" y1="14" x2="3" y2="21"/>'
        '<polyline points="20,10 14,10 14,4"/>'
        '<line x1="21" y1="3" x2="14" y2="10"/>',
        _STROKE,
    ),
    # Close × — two crossing lines
    "close": (
        '<line x1="18" y1="6" x2="6" y2="18"/>'
        '<line x1="6" y1="6" x2="18" y2="18"/>',
        _STROKE,
    ),
    # Headphones — meeting translation mode
    "headphones": (
        '<path d="M3 18v-6a9 9 0 0 1 18 0v6"/>'
        '<path d="M21 19a2 2 0 0 1-2 2h-1a2 2 0 0 1-2-2v-3a2 2 0 0 1 2-2h3z"/>'
        '<path d="M3 19a2 2 0 0 0 2 2h1a2 2 0 0 0 2-2v-3a2 2 0 0 0-2-2H3z"/>',
        _STROKE,
    ),
    # Gear — settings (optional, for future use)
    "settings": (
        '<circle cx="12" cy="12" r="3"/>'
        '<path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06'
        ' a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09'
        ' A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83'
        ' l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09'
        ' A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83'
        ' l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09'
        ' a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83'
        ' l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09'
        ' a1.65 1.65 0 0 0-1.51 1z"/>',
        _STROKE,
    ),
}


def get(name: str, color: str, size: int = 16) -> QIcon:
    """Return a QIcon rendering of ``name`` filled/stroked with ``color``."""
    body, mode = _ICONS[name]

    if mode == _STROKE:
        root_attrs = (
            f'fill="none" stroke="{color}" stroke-width="2"'
            f' stroke-linecap="round" stroke-linejoin="round"'
        )
    else:
        root_attrs = f'fill="{color}" stroke="none"'

    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg"'
        f' viewBox="0 0 24 24" {root_attrs}>{body}</svg>'
    )

    renderer = QSvgRenderer(QByteArray(svg.encode()))
    px = QPixmap(size, size)
    px.fill(Qt.GlobalColor.transparent)
    painter = QPainter(px)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return QIcon(px)
