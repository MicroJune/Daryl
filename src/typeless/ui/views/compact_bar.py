"""Compact floating pill bar — frameless, always-on-top, drag-able."""
from __future__ import annotations

from PyQt6.QtCore import QPoint, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPainterPath
from PyQt6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QWidget,
)

from typeless.ui import icons, theme


class _DragScrollLabel(QWidget):
    """Status text label that can scroll horizontally with the mouse wheel.

    Left-button events are ignored so the parent pill window can still be
    dragged from the text area.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._text = ""
        self._color = theme.SECONDARY
        self._offset = 0.0
        self.setCursor(Qt.CursorShape.SizeAllCursor)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )

    def set_text(self, text: str) -> None:
        self._text = text
        self._offset = 0.0
        self.setToolTip(text)
        self.updateGeometry()
        self._sync_cursor()
        self.update()

    def set_color(self, color: str) -> None:
        self._color = color
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(120, self.fontMetrics().height() + 4)

    def minimumSizeHint(self) -> QSize:
        return QSize(60, self.fontMetrics().height() + 4)

    def _sync_cursor(self) -> None:
        self.setCursor(Qt.CursorShape.SizeAllCursor)

    def _text_width(self) -> float:
        return float(self.fontMetrics().horizontalAdvance(self._text))

    def text_width(self) -> int:
        return int(self._text_width())

    def _max_offset(self) -> float:
        return max(0.0, self._text_width() - self.width() + 2)

    def paintEvent(self, _) -> None:
        p = QPainter(self)
        p.setFont(self.font())
        p.setPen(QColor(self._color))
        p.setClipRect(self.rect())
        p.drawText(
            QRectF(-self._offset, 0, self._text_width() + 4, float(self.height())),
            Qt.AlignmentFlag.AlignVCenter,
            self._text,
        )

    def mousePressEvent(self, e) -> None:
        e.ignore()

    def mouseMoveEvent(self, e) -> None:
        e.ignore()

    def mouseReleaseEvent(self, e) -> None:
        e.ignore()

    def wheelEvent(self, e) -> None:
        max_offset = self._max_offset()
        if max_offset <= 0:
            e.ignore()
            return
        delta = e.angleDelta().x() or e.angleDelta().y()
        if delta:
            self._offset = max(0.0, min(max_offset, self._offset - delta / 2))
            self.update()
            e.accept()
        else:
            e.ignore()

    def resizeEvent(self, e) -> None:
        self._offset = min(self._offset, max(0.0, self._max_offset()))
        self._sync_cursor()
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

    _W, _H, _R = 282, 46, 23  # default width, height, corner radius
    _MAX_W = 560
    _NON_TEXT_W = 171  # margins, dot, buttons, and fixed inter-item spacing

    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedHeight(self._H)
        self.resize(self._W, self._H)
        self._drag_anchor = QPoint()
        self._drag_origin = QPoint()
        self._recording = False
        self._processing = False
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
        self._dot.setCursor(Qt.CursorShape.SizeAllCursor)
        self._dot.installEventFilter(self)

        self._lbl = _DragScrollLabel()
        self._lbl.setFont(theme.make_font(11))
        self._lbl.set_text("Ready")
        self._lbl.installEventFilter(self)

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
        row.addWidget(self._lbl, 1)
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
            f" border: none; border-radius: {radius}px; }}"
            f"QPushButton:hover {{ background: {hover_bg}; }}"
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
        if obj in (getattr(self, "_dot", None), getattr(self, "_lbl", None)):
            if event.type() == QEvent.Type.MouseButtonPress:  # type: ignore[union-attr]
                if event.button() == Qt.MouseButton.LeftButton:  # type: ignore[union-attr]
                    self._start_drag(event)  # type: ignore[arg-type]
                    return True
            elif event.type() == QEvent.Type.MouseMove:  # type: ignore[union-attr]
                if event.buttons() & Qt.MouseButton.LeftButton:  # type: ignore[union-attr]
                    self._update_drag(event)  # type: ignore[arg-type]
                    return True
            elif event.type() == QEvent.Type.MouseButtonRelease:  # type: ignore[union-attr]
                if event.button() == Qt.MouseButton.LeftButton:  # type: ignore[union-attr]
                    return True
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
            self._start_drag(event)

    def mouseMoveEvent(self, event) -> None:
        if event.buttons() & Qt.MouseButton.LeftButton:
            self._update_drag(event)

    def _start_drag(self, event) -> None:
        self._drag_anchor = event.globalPosition().toPoint()
        self._drag_origin = self.pos()

    def _update_drag(self, event) -> None:
        delta = event.globalPosition().toPoint() - self._drag_anchor
        self.move(self._drag_origin + delta)

    # ── Paint pill background ─────────────────────────────────────── #

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        path = QPainterPath()
        path.addRoundedRect(0, 0, self.width(), self.height(), self._R, self._R)

        accent = self._activity_color()

        # Solid, opaque fill — same dark background in every state so the pill
        # always matches the rest of the app instead of going translucent.
        p.fillPath(path, QColor(theme.BG))

        # Border carries the activity color; the status dot does the rest.
        pen = p.pen()
        pen.setColor(QColor(accent or theme.BORDER))
        pen.setWidthF(1.6 if accent else 1.0)
        p.setPen(pen)
        p.drawPath(path)
        p.end()

    # ── Public slots ─────────────────────────────────────────────── #

    def set_status(self, text: str) -> None:
        self._lbl.set_text(text)
        self._fit_to_status_text()
        self._dot.setStyleSheet(theme.status_dot_style(text))
        self._processing = self._is_processing_status(text)
        self._apply_activity_visuals()

    def _is_processing_status(self, text: str) -> bool:
        tl = text.lower()
        return any(
            kw in tl
            for kw in (
                "processing",
                "polishing",
                "translating",
                "injecting",
                "preparing",
                "loading",
                "disabled",
                "still processing",
            )
        )

    def _activity_color(self) -> str | None:
        if self._recording:
            return theme.RED
        if self._processing:
            return theme.AMBER
        return None

    def _apply_activity_visuals(self) -> None:
        self._lbl.set_color(theme.TEXT if self._activity_color() else theme.SECONDARY)
        self.update()

    def _fit_to_status_text(self) -> None:
        screen = QApplication.screenAt(self.geometry().center())
        if screen is None:
            screen = QApplication.primaryScreen()
        available = screen.availableGeometry() if screen else None
        screen_limit = int(available.width() * 0.72) if available else self._MAX_W
        max_width = max(self._W, min(self._MAX_W, screen_limit))
        text_width = self._lbl.text_width()
        new_width = max(self._W, min(max_width, self._NON_TEXT_W + text_width + 12))
        if new_width == self.width():
            return
        self.resize(new_width, self._H)
        if available is not None:
            max_x = available.right() - self.width() + 1
            max_y = available.bottom() - self.height() + 1
            x = min(max(self.x(), available.left()), max_x)
            y = min(max(self.y(), available.top()), max_y)
            self.move(x, y)

    def set_recording(self, recording: bool) -> None:
        self._recording = recording
        if recording:
            self._processing = False
        if recording:
            icon_name, bg, hover = "stop", theme.RED, theme.RED_HOVER
            tooltip = "Stop recording"
        else:
            icon_name, bg, hover = "mic", theme.BLUE, theme.BLUE_HOVER
            tooltip = "Start recording"
        icon_size = 16
        self._rec_btn.setIcon(icons.get(icon_name, theme.TEXT, icon_size))
        self._rec_btn.setIconSize(QSize(icon_size, icon_size))
        self._rec_btn.setToolTip(tooltip)
        radius = self._rec_btn.width() // 2
        self._rec_btn.setStyleSheet(
            f"QPushButton {{ background: {bg}; border: none; border-radius: {radius}px; }}"
            f"QPushButton:hover {{ background: {hover}; }}"
            f"QPushButton:disabled {{ background: {theme.BORDER}; }}"
        )
        self._apply_activity_visuals()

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
            f" border: none; border-radius: {radius}px; }}"
            f"QPushButton:hover {{ background: {hover}; }}"
        )
