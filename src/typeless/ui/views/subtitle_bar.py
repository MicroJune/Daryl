"""Floating subtitle window for meeting translation mode."""
from __future__ import annotations

from PyQt6.QtCore import QPoint, Qt, QTimer
from PyQt6.QtGui import QColor, QPainter, QPainterPath
from PyQt6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

from typeless.ui import theme

_R = 14
_HIDE_AFTER_MS = 15_000   # auto-hide after 15 s of silence
_BG_ALPHA = 235           # near-opaque so text stays readable over bright content

# Live (not yet finalized) text is slightly dimmed so the viewer can tell
# provisional partials from the settled, full-quality subtitle.
_FINAL_COLOR = theme.TEXT
_PARTIAL_COLOR = "#c8c8cd"


class SubtitleBar(QWidget):
    """Always-on-top translucent subtitle strip, positioned at the bottom of the screen.

    Shows the current sentence only: animated listening dots while VAD detects
    speech, live partial text while an utterance is still in progress, and the
    final translation as soon as it arrives.
    """

    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        screen = QApplication.primaryScreen().availableGeometry()
        w = min(int(screen.width() * 0.85), 1100)
        self.setFixedWidth(w)
        self._drag_anchor = QPoint()
        self._drag_origin = QPoint()
        self._build()

        # Auto-hide
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide)

        # Listening indicator animation ("● ", "● ● ", "● ● ●", "● ●")
        self._dot_frames = ["●", "● ●", "● ● ●", "● ●"]
        self._dot_idx = 0
        self._dot_timer = QTimer(self)
        self._dot_timer.setInterval(380)
        self._dot_timer.timeout.connect(self._cycle_dots)

        self._position_bottom_center()

    # ── Construction ──────────────────────────────────────────────── #

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 14, 28, 14)
        layout.setSpacing(6)

        # Current translated sentence (large, bright, bold — the main line)
        self._curr_lbl = QLabel("")
        self._curr_lbl.setFont(theme.make_font(19, bold=True))
        self._set_curr_color(_FINAL_COLOR)
        self._curr_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._curr_lbl.setWordWrap(True)

        # Original-language text OR animated listening dots (secondary)
        self._indicator_lbl = QLabel("")
        self._indicator_lbl.setFont(theme.make_font(12))
        self._indicator_lbl.setStyleSheet(
            f"color: {theme.BLUE}; background: transparent;"
        )
        self._indicator_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._indicator_lbl.setWordWrap(True)

        layout.addWidget(self._curr_lbl)
        layout.addWidget(self._indicator_lbl)

    def _set_curr_color(self, color: str) -> None:
        self._curr_lbl.setStyleSheet(f"color: {color}; background: transparent;")

    def _fit_height(self) -> None:
        """Resize height to content and reposition at bottom center."""
        self.adjustSize()
        screen = QApplication.primaryScreen().availableGeometry()
        x = screen.x() + (screen.width() - self.width()) // 2
        y = screen.y() + screen.height() - self.height() - 48
        self.move(x, y)

    def _position_bottom_center(self) -> None:
        self._fit_height()

    # ── Public API ────────────────────────────────────────────────── #

    def show_listening(self) -> None:
        """Called when VAD detects speech start — show animated dots."""
        if not self.isVisible():
            self.show()
        self._hide_timer.stop()
        if not self._dot_timer.isActive():
            self._dot_idx = 0
            self._dot_timer.start()

    def show_partial(self, original: str, translated: str) -> None:
        """Called with the in-progress transcription while speech continues."""
        self._dot_timer.stop()
        self._set_curr_color(_PARTIAL_COLOR)
        self._curr_lbl.setText(translated)
        self._indicator_lbl.setText(original)
        if not self.isVisible():
            self.show()
        self._fit_height()
        # Speech is still in progress — keep the bar up.
        self._hide_timer.stop()

    def show_subtitle(self, original: str, translated: str) -> None:
        """Called when ASR + translation is complete for one utterance."""
        self._dot_timer.stop()
        self._set_curr_color(_FINAL_COLOR)
        self._curr_lbl.setText(translated)
        self._indicator_lbl.setText(original)
        if not self.isVisible():
            self.show()
        self._fit_height()
        self._hide_timer.start(_HIDE_AFTER_MS)

    # ── Animation ─────────────────────────────────────────────────── #

    def _cycle_dots(self) -> None:
        self._indicator_lbl.setText(self._dot_frames[self._dot_idx % len(self._dot_frames)])
        self._dot_idx += 1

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
        path.addRoundedRect(0, 0, self.width(), self.height(), _R, _R)

        bg = QColor(theme.BG)
        bg.setAlpha(_BG_ALPHA)
        p.fillPath(path, bg)

        pen = p.pen()
        pen.setColor(QColor(theme.BORDER))
        pen.setWidthF(1.0)
        p.setPen(pen)
        p.drawPath(path)
        p.end()
