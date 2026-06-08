"""Settings dialog — hotkey, API key, and output format configuration."""
from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from typeless.config import Config
from typeless.hotkeys import format_hotkey
from typeless.ui import theme
from typeless.ui.widgets.segmented_button import SegmentedButton

# Maps internal format key → display label (order determines button order)
_FORMAT_LABELS: dict[str, str] = {
    "normal":   "Normal",
    "sentence": "Sentence",
    "lower":    "lower",
    "snake":    "snake_case",
    "camel":    "camelCase",
}
_FORMAT_VALUES: dict[str, str] = {v: k for k, v in _FORMAT_LABELS.items()}

_FORMAT_TIPS: list[str] = [
    "Normal — inject text as-is",
    "Sentence — capitalize first letter, add period",
    "lower — convert all text to lowercase",
    "snake_case — spaces to underscores, all lowercase",
    "camelCase — fuse words with capitals (e.g. myVariable)",
]

_FMT_DISPLAY = list(_FORMAT_LABELS.values())


class SettingsDialog(QDialog):
    """Modal settings panel.

    The dialog owns UI only. Config persistence is done here for simple
    fields (API key, format). Hotkey capture is delegated to the controller
    via a signal so the global keyboard hook can do its work.
    """

    hotkey_change_requested = pyqtSignal()

    def __init__(self, config: Config, parent=None) -> None:
        super().__init__(parent, Qt.WindowType.WindowStaysOnTopHint)
        self._config = config
        self.setWindowTitle("Settings")
        self.setFixedSize(320, 460)
        self.setStyleSheet(f"QDialog {{ background: {theme.BG}; }}")
        self._build()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(0)

        root.addWidget(self._section("HOTKEY"))
        root.addWidget(self._build_hotkey_card())
        root.addSpacing(18)

        root.addWidget(self._section("TRANSLATION"))
        root.addWidget(self._build_translation_card())
        root.addSpacing(18)

        root.addWidget(self._section(
            "FORMAT — applied after transcription, independent of Polish"
        ))
        root.addWidget(self._build_format_card())
        root.addStretch()

    # ── Section builders ─────────────────────────────────────────── #

    def _build_hotkey_card(self) -> QFrame:
        card = self._card()
        row = QHBoxLayout(card)
        row.setContentsMargins(14, 12, 14, 12)

        self._hotkey_lbl = QLabel(format_hotkey(self._config.hotkey))
        self._hotkey_lbl.setFont(theme.make_font(13, bold=True))
        self._hotkey_lbl.setStyleSheet(
            f"color: {theme.TEXT}; background: transparent;"
        )

        self._change_btn = QPushButton("Change")
        self._change_btn.setFont(theme.make_font(11))
        self._change_btn.setFixedSize(70, 28)
        self._change_btn.setStyleSheet(theme.GHOST_BTN)
        self._change_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._change_btn.clicked.connect(self._on_change_clicked)

        row.addWidget(self._hotkey_lbl)
        row.addStretch()
        row.addWidget(self._change_btn)
        return card

    def _build_translation_card(self) -> QFrame:
        card = self._card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(6)

        key_lbl = QLabel("DashScope API Key")
        key_lbl.setFont(theme.make_font(11))
        key_lbl.setStyleSheet(f"color: {theme.SECONDARY}; background: transparent;")
        layout.addWidget(key_lbl)

        self._api_entry = QLineEdit()
        self._api_entry.setEchoMode(QLineEdit.EchoMode.Password)
        self._api_entry.setFont(theme.make_font(12))
        self._api_entry.setPlaceholderText("sk-...")
        self._api_entry.setFixedHeight(32)
        self._api_entry.setStyleSheet(theme.ENTRY_STYLE)
        if self._config.dashscope_api_key:
            self._api_entry.setText(self._config.dashscope_api_key)
        self._api_entry.returnPressed.connect(self._save_key)
        layout.addWidget(self._api_entry)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        save_btn = QPushButton("Save")
        save_btn.setFont(theme.make_font(12))
        save_btn.setFixedSize(80, 28)
        save_btn.setStyleSheet(
            f"QPushButton {{ background: {theme.BLUE}; color: {theme.TEXT};"
            f" border: none; border-radius: 14px; }}"
            f"QPushButton:hover {{ background: {theme.BLUE_HOVER}; }}"
        )
        save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        save_btn.clicked.connect(self._save_key)

        clear_btn = QPushButton("Clear")
        clear_btn.setFont(theme.make_font(12))
        clear_btn.setFixedSize(70, 28)
        clear_btn.setStyleSheet(theme.GHOST_BTN)
        clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        clear_btn.clicked.connect(self._api_entry.clear)

        btn_row.addStretch()
        btn_row.addWidget(clear_btn)
        btn_row.addWidget(save_btn)
        layout.addLayout(btn_row)
        return card

    def _build_format_card(self) -> QFrame:
        card = self._card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 10, 14, 12)
        layout.setSpacing(6)

        self._fmt_desc = QLabel()
        self._fmt_desc.setFont(theme.make_font(10))
        self._fmt_desc.setStyleSheet(
            f"color: {theme.SECONDARY}; background: transparent;"
        )
        self._fmt_desc.setWordWrap(True)
        layout.addWidget(self._fmt_desc)

        self._fmt_btn = SegmentedButton(_FMT_DISPLAY, columns=3)
        initial_label = _FORMAT_LABELS.get(self._config.format_mode, "Normal")
        self._fmt_btn.set_value(initial_label)
        self._update_fmt_desc(initial_label)

        # Per-button tooltips
        for val, btn in self._fmt_btn._buttons.items():
            if val in _FMT_DISPLAY:
                btn.setToolTip(_FORMAT_TIPS[_FMT_DISPLAY.index(val)])

        self._fmt_btn.selection_changed.connect(self._on_format_change)
        layout.addWidget(self._fmt_btn)
        return card

    # ── Helpers ───────────────────────────────────────────────────── #

    def _section(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setFont(theme.make_font(10, bold=True))
        lbl.setStyleSheet(f"color: {theme.SECONDARY}; background: transparent;")
        lbl.setContentsMargins(0, 0, 0, 6)
        return lbl

    def _card(self) -> QFrame:
        frame = QFrame()
        frame.setStyleSheet(theme.CARD_STYLE)
        return frame

    def _update_fmt_desc(self, label: str) -> None:
        if label in _FMT_DISPLAY:
            self._fmt_desc.setText(_FORMAT_TIPS[_FMT_DISPLAY.index(label)])

    # ── Slots ─────────────────────────────────────────────────────── #

    def _on_change_clicked(self) -> None:
        self._hotkey_lbl.setText("Press a key…")
        self._hotkey_lbl.setStyleSheet(
            f"color: {theme.SECONDARY}; background: transparent;"
        )
        self._change_btn.setEnabled(False)
        self.hotkey_change_requested.emit()

    def _on_format_change(self, label: str) -> None:
        self._config.format_mode = _FORMAT_VALUES.get(label, "normal")
        self._config.save()
        self._update_fmt_desc(label)

    def _save_key(self) -> None:
        self._config.dashscope_api_key = self._api_entry.text().strip()
        self._config.save()
        self.accept()

    # ── Called by controller after hotkey capture ─────────────────── #

    def hotkey_captured(self, hotkey: str | None) -> None:
        """Update the displayed hotkey label after a capture attempt."""
        self._hotkey_lbl.setStyleSheet(
            f"color: {theme.TEXT}; background: transparent;"
        )
        self._hotkey_lbl.setText(format_hotkey(hotkey or self._config.hotkey))
        self._change_btn.setEnabled(True)
