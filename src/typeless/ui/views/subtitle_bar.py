"""Floating subtitle window for meeting translation mode."""
from __future__ import annotations

from PyQt6.QtCore import QPoint, Qt, QTimer
from PyQt6.QtGui import QColor, QPainter, QPainterPath
from PyQt6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

from typeless.ui import theme

_W, _H, _R = 700, 80, 12
_HIDE_AFTER_MS = 5_000  # auto-hide after 5 s of silence


class SubtitleBar(QWidget):
    """Always-on-top translucent subtitle strip, positioned at the bottom of the screen.

    Drag to reposition. Hides automatically when no subtitle arrives for 5 seconds.
    """

    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(_W, _H)
        self._drag_anchor = QPoint()
        self._drag_origin = QPoint()
        self._build()

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide)

        self._position_bottom_center()

    # ── Construction ──────────────────────────────────────────────── #

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 10, 20, 10)
        layout.setSpacing(4)

        self._original_lbl = QLabel("")
        self._original_lbl.setFont(theme.make_font(11))
        self._original_lbl.setStyleSheet(
            f"color: {theme.SECONDARY}; background: transparent;"
        )
        self._original_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._translated_lbl = QLabel("")
        self._translated_lbl.setFont(theme.make_font(15, bold=True))
        self._translated_lbl.setStyleSheet(
            f"color: {theme.TEXT}; background: transparent;"
        )
        self._translated_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        layout.addWidget(self._original_lbl)
        layout.addWidget(self._translated_lbl)

    def _position_bottom_center(self) -> None:
        screen = QApplication.primaryScreen().availableGeometry()
        x = screen.x() + (screen.width() - _W) // 2
        y = screen.y() + screen.height() - _H - 48
        self.move(x, y)

    # ── Public API ────────────────────────────────────────────────── #

    def show_subtitle(self, original: str, translated: str) -> None:
        self._original_lbl.setText(original)
        self._translated_lbl.setText(translated)
        if not self.isVisible():
            self.show()
        self._hide_timer.start(_HIDE_AFTER_MS)

    # ── Drag ─────────────────────────────────────────────────────── #

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_anchor = event.globalPosition().toPoint()
            self._drag_origin = self.pos()

    def mouseMoveEvent(self, event) -> None:
        if event.buttons() & Qt.MouseButton.LeftButton:
            delta = event.globalPosition().toPoint() - self._drag_anchor
            self.move(self._drag_origin + delta)

    # ── Background ────────────────────────────────────────────────── #

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        path = QPainterPath()
        path.addRoundedRect(0, 0, _W, _H, _R, _R)

        bg = QColor(theme.BG)
        bg.setAlpha(210)
        p.fillPath(path, bg)

        pen = p.pen()
        pen.setColor(QColor(theme.BORDER))
        pen.setWidthF(1.0)
        p.setPen(pen)
        p.drawPath(path)
        p.end()
