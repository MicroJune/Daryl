"""Floating subtitle window for meeting translation mode."""
from __future__ import annotations

from PyQt6.QtCore import QPoint, Qt, QTimer
from PyQt6.QtGui import QColor, QPainter, QPainterPath
from PyQt6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

from typeless.ui import theme

_R = 12
_HIDE_AFTER_MS = 15_000   # auto-hide after 15 s of silence
_WORD_INTERVAL_MS = 75    # delay between each word appearing


class SubtitleBar(QWidget):
    """Always-on-top translucent subtitle strip, positioned at the bottom of the screen.

    Shows rolling two-line display (previous + current), animated listening dots
    while VAD detects speech, and word-by-word reveal when a translation arrives.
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

        # Word-by-word animation
        self._pending_words: list[str] = []
        self._shown_words: list[str] = []
        self._word_timer = QTimer(self)
        self._word_timer.setInterval(_WORD_INTERVAL_MS)
        self._word_timer.timeout.connect(self._reveal_next_word)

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
        layout.setContentsMargins(20, 10, 20, 10)
        layout.setSpacing(2)

        # Previous translated sentence (dim, smaller — scrolls up)
        self._prev_lbl = QLabel("")
        self._prev_lbl.setFont(theme.make_font(11))
        self._prev_lbl.setStyleSheet(
            f"color: {theme.SECONDARY}; background: transparent;"
        )
        self._prev_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._prev_lbl.setWordWrap(True)

        # Current translated sentence revealed word-by-word (bright, bold)
        self._curr_lbl = QLabel("")
        self._curr_lbl.setFont(theme.make_font(15, bold=True))
        self._curr_lbl.setStyleSheet(
            f"color: {theme.TEXT}; background: transparent;"
        )
        self._curr_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._curr_lbl.setWordWrap(True)

        # Original-language text OR animated listening dots (small, secondary)
        self._indicator_lbl = QLabel("")
        self._indicator_lbl.setFont(theme.make_font(10))
        self._indicator_lbl.setStyleSheet(
            f"color: {theme.BLUE}; background: transparent;"
        )
        self._indicator_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._indicator_lbl.setWordWrap(True)

        layout.addWidget(self._prev_lbl)
        layout.addWidget(self._curr_lbl)
        layout.addWidget(self._indicator_lbl)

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

    def show_subtitle(self, original: str, translated: str) -> None:
        """Called when ASR + translation is complete for one utterance."""
        # Stop listening dots
        self._dot_timer.stop()

        # Flush any ongoing word animation immediately so prev line is complete
        if self._pending_words:
            self._shown_words.extend(self._pending_words)
            self._pending_words = []
            self._word_timer.stop()
            self._curr_lbl.setText(" ".join(self._shown_words))

        # Roll current → previous row
        if self._shown_words:
            self._prev_lbl.setText(" ".join(self._shown_words))

        # Show original language in the indicator row
        self._indicator_lbl.setText(original)

        # Start word-by-word animation for translated text
        self._shown_words = []
        self._curr_lbl.setText("")
        self._pending_words = translated.split()
        self._word_timer.start()

        if not self.isVisible():
            self.show()
        self._fit_height()
        self._hide_timer.start(_HIDE_AFTER_MS)

    # ── Animation ─────────────────────────────────────────────────── #

    def _reveal_next_word(self) -> None:
        if not self._pending_words:
            self._word_timer.stop()
            return
        self._shown_words.append(self._pending_words.pop(0))
        self._curr_lbl.setText(" ".join(self._shown_words))
        self._fit_height()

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
        bg.setAlpha(210)
        p.fillPath(path, bg)

        pen = p.pen()
        pen.setColor(QColor(theme.BORDER))
        pen.setWidthF(1.0)
        p.setPen(pen)
        p.drawPath(path)
        p.end()
