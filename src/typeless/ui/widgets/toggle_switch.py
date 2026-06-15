"""Animated iOS-style toggle switch."""
from __future__ import annotations

from PyQt6.QtCore import (
    QEasingCurve,
    QPropertyAnimation,
    QSize,
    Qt,
    pyqtProperty,
    pyqtSignal,
)
from PyQt6.QtGui import QColor, QPainter, QPainterPath
from PyQt6.QtWidgets import QAbstractButton, QSizePolicy

from typeless.ui import theme


class ToggleSwitch(QAbstractButton):
    """Pill-shaped animated toggle that mimics the Apple/iOS switch style."""

    toggled_state = pyqtSignal(bool)

    _W, _H, _D = 40, 22, 18  # track width/height, thumb diameter (iOS proportions)

    def __init__(self, parent=None, *, checked: bool = False) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._x: int = self._x_on() if checked else self._x_off()

        self._anim = QPropertyAnimation(self, b"_thumb_x", self)
        self._anim.setDuration(120)
        self._anim.setEasingCurve(QEasingCurve.Type.InOutSine)

        self.toggled.connect(self._on_toggled)

    # ── Thumb position (animated property) ───────────────────────── #

    def _x_off(self) -> int:
        return 2

    def _x_on(self) -> int:
        return self._W - self._D - 2

    @pyqtProperty(int)
    def _thumb_x(self) -> int:
        return self._x

    @_thumb_x.setter  # type: ignore[no-redef]
    def _thumb_x(self, value: int) -> None:
        self._x = value
        self.update()

    def _on_toggled(self, checked: bool) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._x)
        self._anim.setEndValue(self._x_on() if checked else self._x_off())
        self._anim.start()
        self.toggled_state.emit(checked)

    # ── Paint ─────────────────────────────────────────────────────── #

    def sizeHint(self) -> QSize:
        return QSize(self._W, self._H)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        track = QPainterPath()
        r = self._H / 2
        track.addRoundedRect(0, 0, self._W, self._H, r, r)
        p.fillPath(track, QColor(theme.BLUE if self.isChecked() else theme.BORDER))

        thumb = QPainterPath()
        y = (self._H - self._D) // 2
        thumb.addEllipse(self._x, y, self._D, self._D)
        p.fillPath(thumb, QColor(theme.TEXT))
        p.end()
