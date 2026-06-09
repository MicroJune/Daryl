"""Compact floating pill bar — frameless, always-on-top, drag-able."""
from __future__ import annotations

from PyQt6.QtCore import QPoint, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPainterPath
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from typeless.ui import icons, theme


class _DragScrollLabel(QWidget):
    """Status text label that scrolls horizontally when dragged with the mouse.

    When the full text fits, mouse events are ignored so the parent pill
    window can still be dragged. When text overflows, left-button drag
    scrolls the visible portion instead.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._text = ""
        self._offset = 0.0
        self._drag_x: float | None = None
        self._drag_offset = 0.0

    def set_text(self, text: str) -> None:
        self._text = text
        self._offset = 0.0
        self.setCursor(
            Qt.CursorShape.SizeHorCursor
            if self._max_offset() > 0
            else Qt.CursorShape.ArrowCursor
        )
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(40, self.fontMetrics().height() + 4)

    def _text_width(self) -> float:
        return float(self.fontMetrics().horizontalAdvance(self._text))

    def _max_offset(self) -> float:
        return max(0.0, self._text_width() - self.width() + 2)

    def paintEvent(self, _) -> None:
        p = QPainter(self)
        p.setFont(self.font())
        p.setPen(QColor(theme.SECONDARY))
        p.setClipRect(self.rect())
        p.drawText(
            QRectF(-self._offset, 0, self._text_width() + 4, float(self.height())),
            Qt.AlignmentFlag.AlignVCenter,
            self._text,
        )

    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton and self._max_offset() > 0:
            self._drag_x = e.position().x()
            self._drag_offset = self._offset
            e.accept()
        else:
            e.ignore()

    def mouseMoveEvent(self, e) -> None:
        if self._drag_x is not None:
            delta = e.position().x() - self._drag_x
            self._offset = max(0.0, min(self._max_offset(), self._drag_offset - delta))
            self.update()
            e.accept()

    def mouseReleaseEvent(self, e) -> None:
        if self._drag_x is not None:
            self._drag_x = None
            e.accept()
        else:
            e.ignore()

    def resizeEvent(self, e) -> None:
        self._offset = min(self._offset, max(0.0, self._max_offset()))
        super().resizeEvent(e)


class CompactBar(QWidget):
    """Pill-shaped frameless window shown in compact mode.

    The rounded background is painted via paintEvent so the widget
    itself is fully transparent — no color-key tricks needed.
    """

    record_clicked = pyqtSignal()
    expand_clicked = pyqtSignal()
    close_clicked = pyqtSignal()
    meeting_clicked = pyqtSignal()

    _W, _H, _R = 282, 46, 23  # width, height, corner radius

    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(self._W, self._H)
        self._drag_anchor = QPoint()
        self._drag_origin = QPoint()
        self._build()

    # ── Construction ──────────────────────────────────────────────── #

    def _build(self) -> None:
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 0, 10, 0)
        row.setSpacing(0)

        # Status indicator
        self._dot = QLabel("●")
        self._dot.setFont(theme.make_font(8))
        self._dot.setStyleSheet(theme.status_dot_style("ready"))
        self._dot.setFixedWidth(12)

        self._lbl = _DragScrollLabel()
        self._lbl.setFont(theme.make_font(11))
        self._lbl.set_text("Ready")

        # Action buttons
        self._rec_btn = self._action_btn(
            icon_name="mic",
            icon_color=theme.TEXT,
            icon_size=16,
            bg=theme.BLUE,
            hover=theme.BLUE_HOVER,
            btn_size=32,
            tooltip="Start recording",
        )
        self._rec_btn.clicked.connect(self.record_clicked)

        self._mtg_btn = self._ghost_btn(
            icon_name="headphones",
            icon_color=theme.SECONDARY,
            icon_size=14,
            hover_bg=theme.SURFACE,
            btn_size=28,
            tooltip="Meeting Translation",
        )
        self._mtg_btn.clicked.connect(self.meeting_clicked)

        expand_btn = self._ghost_btn(
            icon_name="expand",
            icon_color=theme.SECONDARY,
            icon_size=13,
            hover_bg=theme.SURFACE,
            btn_size=28,
            tooltip="Restore full window",
        )
        expand_btn.clicked.connect(self.expand_clicked)

        close_btn = self._ghost_btn(
            icon_name="close",
            icon_color=theme.SECONDARY,
            icon_size=12,
            hover_bg=theme.RED,
            hover_icon_color=theme.TEXT,
            btn_size=28,
            tooltip="Quit TypeLess",
        )
        close_btn.clicked.connect(self.close_clicked)

        row.addWidget(self._dot)
        row.addSpacing(5)
        row.addWidget(self._lbl)
        row.addStretch()
        row.addWidget(self._rec_btn)
        row.addSpacing(6)
        row.addWidget(self._mtg_btn)
        row.addSpacing(4)
        row.addWidget(expand_btn)
        row.addSpacing(4)
        row.addWidget(close_btn)

    def _action_btn(
        self,
        *,
        icon_name: str,
        icon_color: str,
        icon_size: int,
        bg: str,
        hover: str,
        btn_size: int,
        tooltip: str,
    ) -> QPushButton:
        btn = QPushButton()
        btn.setIcon(icons.get(icon_name, icon_color, icon_size))
        btn.setIconSize(QSize(icon_size, icon_size))
        btn.setFixedSize(btn_size, btn_size)
        btn.setToolTip(tooltip)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        radius = btn_size // 2
        btn.setStyleSheet(
            f"QPushButton {{ background: {bg}; border: none; border-radius: {radius}px; }}"
            f"QPushButton:hover {{ background: {hover}; }}"
            f"QPushButton:disabled {{ background: {theme.BORDER}; }}"
        )
        return btn

    def _ghost_btn(
        self,
        *,
        icon_name: str,
        icon_color: str,
        icon_size: int,
        hover_bg: str,
        hover_icon_color: str | None = None,
        btn_size: int,
        tooltip: str,
    ) -> QPushButton:
        btn = QPushButton()
        btn.setIcon(icons.get(icon_name, icon_color, icon_size))
        btn.setIconSize(QSize(icon_size, icon_size))
        btn.setFixedSize(btn_size, btn_size)
        btn.setToolTip(tooltip)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        radius = btn_size // 2
        btn.setStyleSheet(
            f"QPushButton {{ background: transparent;"
            f" border: 1px solid {theme.BORDER}; border-radius: {radius}px; }}"
            f"QPushButton:hover {{ background: {hover_bg}; border-color: {hover_bg}; }}"
            f"QPushButton:disabled {{ opacity: 0.4; }}"
        )
        # Swap icon on hover if a different hover color is requested
        if hover_icon_color:
            normal_icon = icons.get(icon_name, icon_color, icon_size)
            hover_icon = icons.get(icon_name, hover_icon_color, icon_size)
            btn.setProperty("_normal_icon", normal_icon)
            btn.setProperty("_hover_icon", hover_icon)
            btn.installEventFilter(self)

        return btn

    # ── Hover icon swap ───────────────────────────────────────────── #

    def eventFilter(self, obj: object, event: object) -> bool:
        from PyQt6.QtCore import QEvent
        if isinstance(obj, QPushButton):
            normal = obj.property("_normal_icon")
            hover = obj.property("_hover_icon")
            if normal and hover:
                if event.type() == QEvent.Type.Enter:  # type: ignore[union-attr]
                    obj.setIcon(hover)
                elif event.type() == QEvent.Type.Leave:  # type: ignore[union-attr]
                    obj.setIcon(normal)
        return super().eventFilter(obj, event)

    # ── Drag ─────────────────────────────────────────────────────── #

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_anchor = event.globalPosition().toPoint()
            self._drag_origin = self.pos()

    def mouseMoveEvent(self, event) -> None:
        if event.buttons() & Qt.MouseButton.LeftButton:
            delta = event.globalPosition().toPoint() - self._drag_anchor
            self.move(self._drag_origin + delta)

    # ── Paint pill background ─────────────────────────────────────── #

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        path = QPainterPath()
        path.addRoundedRect(0, 0, self._W, self._H, self._R, self._R)

        # Fill
        p.fillPath(path, QColor(theme.BG))

        # Subtle border (1px, slightly lighter than BG)
        pen = p.pen()
        pen.setColor(QColor(theme.BORDER))
        pen.setWidthF(1.0)
        p.setPen(pen)
        p.drawPath(path)
        p.end()

    # ── Public slots ─────────────────────────────────────────────── #

    def set_status(self, text: str) -> None:
        self._lbl.set_text(text)
        self._dot.setStyleSheet(theme.status_dot_style(text))

    def set_recording(self, recording: bool) -> None:
        if recording:
            icon_name, bg, hover = "stop", theme.RED, theme.RED_HOVER
        else:
            icon_name, bg, hover = "mic", theme.BLUE, theme.BLUE_HOVER
        icon_size = 16
        self._rec_btn.setIcon(icons.get(icon_name, theme.TEXT, icon_size))
        self._rec_btn.setIconSize(QSize(icon_size, icon_size))
        radius = self._rec_btn.width() // 2
        self._rec_btn.setStyleSheet(
            f"QPushButton {{ background: {bg}; border: none; border-radius: {radius}px; }}"
            f"QPushButton:hover {{ background: {hover}; }}"
            f"QPushButton:disabled {{ background: {theme.BORDER}; }}"
        )

    def set_record_enabled(self, enabled: bool) -> None:
        self._rec_btn.setEnabled(enabled)

    def set_meeting(self, active: bool) -> None:
        bg = theme.BLUE if active else "transparent"
        hover = theme.BLUE_HOVER if active else theme.SURFACE
        icon_color = theme.TEXT if active else theme.SECONDARY
        radius = self._mtg_btn.width() // 2
        self._mtg_btn.setIcon(icons.get("headphones", icon_color, 14))
        self._mtg_btn.setStyleSheet(
            f"QPushButton {{ background: {bg};"
            f" border: 1px solid {theme.BORDER if not active else bg};"
            f" border-radius: {radius}px; }}"
            f"QPushButton:hover {{ background: {hover}; border-color: {hover}; }}"
        )
