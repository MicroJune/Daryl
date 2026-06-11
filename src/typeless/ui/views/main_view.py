"""Main expanded view — pure UI widget, zero business logic."""
from __future__ import annotations

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from typeless.ui import icons, theme
from typeless.ui.widgets.toggle_switch import ToggleSwitch


class MainView(QWidget):
    """300×300 main window body with status, textbox, record button, and options."""

    # Signals emitted up to the controller
    record_clicked = pyqtSignal()
    settings_clicked = pyqtSignal()
    compact_clicked = pyqtSignal()
    polish_toggled = pyqtSignal(bool)
    translate_toggled = pyqtSignal(bool)
    meeting_toggled = pyqtSignal(bool)

    def __init__(
        self,
        parent=None,
        *,
        polish: bool = False,
        translate: bool = False,
        meeting: bool = False,
    ) -> None:
        super().__init__(parent)
        self._build(polish=polish, translate=translate, meeting=meeting)

    def _build(self, *, polish: bool, translate: bool, meeting: bool = False) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 12, 20, 14)
        root.setSpacing(0)

        root.addLayout(self._build_status_row(meeting=meeting))
        root.addSpacing(10)
        root.addWidget(self._build_textbox(), alignment=Qt.AlignmentFlag.AlignHCenter)
        root.addSpacing(14)
        root.addWidget(self._build_record_btn(), alignment=Qt.AlignmentFlag.AlignHCenter)
        root.addSpacing(12)
        root.addWidget(self._build_options_card(polish=polish, translate=translate, meeting=meeting))

    # ── Sub-builders ─────────────────────────────────────────────── #

    def _build_status_row(self, *, meeting: bool) -> QVBoxLayout:
        col = QVBoxLayout()
        col.setSpacing(6)

        self._dot = QLabel("●")
        self._dot.setFont(theme.make_font(9))
        self._dot.setStyleSheet(theme.status_dot_style("ready"))
        self._dot.setFixedWidth(14)

        self._status_lbl = QLabel("Ready to record")
        self._status_lbl.setFont(theme.make_font(12))
        self._status_lbl.setStyleSheet(
            f"color: {theme.SECONDARY}; background: transparent;"
        )

        status_row = QHBoxLayout()
        status_row.setSpacing(0)
        status_row.addWidget(self._dot)
        status_row.addSpacing(5)
        status_row.addWidget(self._status_lbl)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(4)
        btn_row.addStretch()

        self._meeting_btn = self._icon_btn(
            "headphones", None,
            tooltip="Meeting Translation", icon_size=14, btn_size=26,
        )
        self._meeting_btn.setCheckable(True)
        self._meeting_btn.setChecked(meeting)
        self._meeting_btn.toggled.connect(self.meeting_toggled)
        self._apply_meeting_toolbar_style(active=meeting)
        btn_row.addWidget(self._meeting_btn)
        btn_row.addWidget(self._icon_btn(
            "settings", self.settings_clicked,
            tooltip="Settings", icon_size=13, btn_size=26,
        ))
        btn_row.addWidget(self._icon_btn(
            "compact", self.compact_clicked,
            tooltip="Compact mode", icon_size=13, btn_size=26,
        ))

        col.addLayout(status_row)
        col.addLayout(btn_row)
        return col

    def _build_textbox(self) -> QTextEdit:
        box = QTextEdit()
        box.setReadOnly(True)
        box.setFixedSize(260, 76)
        box.setFont(theme.make_font(12))
        box.setStyleSheet(theme.TEXTBOX_STYLE)
        self._textbox = box
        return box

    def _build_record_btn(self) -> QPushButton:
        btn = QPushButton("Start Recording")
        btn.setFont(theme.make_font(13, bold=True))
        btn.setFixedSize(260, 46)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(self.record_clicked)
        self._rec_btn = btn
        self._apply_rec_style(recording=False)
        return btn

    def _build_options_card(self, *, polish: bool, translate: bool, meeting: bool = False) -> QFrame:
        card = QFrame()
        card.setStyleSheet(theme.CARD_STYLE)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(4)

        self._polish_sw = self._switch_row(
            layout, "Polish text", polish,
            "AI cleanup: removes filler words and fixes punctuation (requires API key)",
            self.polish_toggled,
        )
        self._translate_sw = self._switch_row(
            layout, "Translate to English", translate,
            "Translates speech to English via Qwen API (requires API key)",
            self.translate_toggled,
        )
        self._meeting_sw = self._switch_row(
            layout, "Meeting Translation", meeting,
            "Capture speaker audio and translate in real time (local model, no API key)",
            self.meeting_toggled,
        )
        return card

    # ── Helpers ───────────────────────────────────────────────────── #

    def _icon_btn(
        self,
        icon_name: str,
        signal: pyqtSignal | None,  # type: ignore[type-arg]
        *,
        tooltip: str = "",
        icon_size: int = 13,
        btn_size: int = 26,
    ) -> QPushButton:
        btn = QPushButton()
        btn.setIcon(icons.get(icon_name, theme.SECONDARY, icon_size))
        btn.setIconSize(QSize(icon_size, icon_size))
        btn.setFixedSize(btn_size, btn_size)
        btn.setToolTip(tooltip)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        if signal is not None:
            btn.clicked.connect(signal)
        radius = btn_size // 2
        btn.setStyleSheet(
            f"QPushButton {{ background: transparent;"
            f" border: 1px solid {theme.BORDER}; border-radius: {radius}px; }}"
            f"QPushButton:hover {{ background: {theme.SURFACE};"
            f" border-color: {theme.SURFACE}; }}"
        )
        return btn

    def _apply_meeting_toolbar_style(self, *, active: bool) -> None:
        bg = theme.BLUE if active else "transparent"
        hover = theme.BLUE_HOVER if active else theme.SURFACE
        icon_color = theme.TEXT if active else theme.SECONDARY
        border = bg if active else theme.BORDER
        self._meeting_btn.setIcon(icons.get("headphones", icon_color, 14))
        self._meeting_btn.setStyleSheet(
            f"QPushButton {{ background: {bg};"
            f" border: 1px solid {border}; border-radius: 13px; }}"
            f"QPushButton:hover {{ background: {hover}; border-color: {hover}; }}"
        )

    def _switch_row(
        self,
        layout: QVBoxLayout,
        label: str,
        checked: bool,
        tooltip: str,
        signal: pyqtSignal,  # type: ignore[type-arg]
    ) -> ToggleSwitch:
        row = QHBoxLayout()
        lbl = QLabel(label)
        lbl.setFont(theme.make_font(11))
        lbl.setStyleSheet(f"color: {theme.SECONDARY}; background: transparent;")
        lbl.setToolTip(tooltip)

        sw = ToggleSwitch(checked=checked)
        sw.setToolTip(tooltip)
        sw.toggled_state.connect(signal)

        row.addWidget(lbl)
        row.addStretch()
        row.addWidget(sw)
        layout.addLayout(row)
        return sw

    def _apply_rec_style(self, *, recording: bool) -> None:
        if recording:
            bg, hover, text = theme.RED, theme.RED_HOVER, "Stop"
        else:
            bg, hover, text = theme.BLUE, theme.BLUE_HOVER, "Start Recording"
        self._rec_btn.setText(text)
        self._rec_btn.setStyleSheet(
            f"QPushButton {{ background: {bg}; color: {theme.TEXT};"
            f" border: none; border-radius: 23px; }}"
            f"QPushButton:hover {{ background: {hover}; }}"
            f"QPushButton:disabled {{ background: {theme.BORDER};"
            f" color: {theme.SECONDARY}; }}"
        )

    # ── Public slots (called by controller) ───────────────────────── #

    def set_status(self, text: str) -> None:
        self._status_lbl.setText(text)
        self._dot.setStyleSheet(theme.status_dot_style(text))

    def set_text(self, text: str) -> None:
        self._textbox.setPlainText(text)

    def set_recording(self, recording: bool) -> None:
        self._apply_rec_style(recording=recording)

    def set_record_enabled(self, enabled: bool) -> None:
        self._rec_btn.setEnabled(enabled)

    def set_meeting_checked(self, checked: bool) -> None:
        """Sync toggle state without emitting meeting_toggled."""
        self._meeting_sw.blockSignals(True)
        self._meeting_sw.setChecked(checked)
        self._meeting_sw.blockSignals(False)
        self._meeting_btn.blockSignals(True)
        self._meeting_btn.setChecked(checked)
        self._meeting_btn.blockSignals(False)
        self._apply_meeting_toolbar_style(active=checked)
