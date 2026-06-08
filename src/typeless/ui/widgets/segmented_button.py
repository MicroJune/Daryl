"""Horizontal segmented control (mutually exclusive button group)."""
from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QButtonGroup, QGridLayout, QHBoxLayout, QPushButton, QWidget

from typeless.ui import theme


class SegmentedButton(QWidget):
    """A strip of mutually exclusive toggle buttons, like a segmented control.

    Pass ``columns`` to wrap into a grid (e.g. 5 buttons with columns=3 → 3+2).
    Adding new segments: just pass more values to the constructor — no other
    changes needed.
    """

    selection_changed = pyqtSignal(str)

    def __init__(self, values: list[str], parent=None, columns: int = 0) -> None:
        super().__init__(parent)
        self._values = values
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._buttons: dict[str, QPushButton] = {}

        use_grid = columns > 0 and columns < len(values)
        if use_grid:
            layout = QGridLayout(self)
            layout.setHorizontalSpacing(2)
            layout.setVerticalSpacing(4)
            layout.setContentsMargins(0, 0, 0, 0)
        else:
            layout = QHBoxLayout(self)
            layout.setSpacing(2)
            layout.setContentsMargins(0, 0, 0, 0)

        for i, val in enumerate(values):
            btn = QPushButton(val)
            btn.setCheckable(True)
            btn.setFont(theme.make_font(10))
            btn.setFixedHeight(26)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self._group.addButton(btn, i)
            self._buttons[val] = btn
            if use_grid:
                row, col = divmod(i, columns)
                # Last row: if fewer buttons than columns, span remaining cols
                n_last_row = len(values) % columns or columns
                if row == len(values) // columns and n_last_row < columns:
                    col_span = 1
                    # Center last-row buttons by offsetting start col
                    offset = (columns - n_last_row) // 2
                    layout.addWidget(btn, row, col + offset)
                else:
                    layout.addWidget(btn, row, col)
            else:
                layout.addWidget(btn)

        self._refresh_styles()
        self._group.idToggled.connect(self._on_toggled)

    def _on_toggled(self, btn_id: int, checked: bool) -> None:
        if checked:
            self._refresh_styles()
            self.selection_changed.emit(self._values[btn_id])

    def _refresh_styles(self) -> None:
        for val, btn in self._buttons.items():
            if btn.isChecked():
                btn.setStyleSheet(
                    f"QPushButton {{ background: {theme.BLUE}; color: {theme.TEXT};"
                    f" border: none; border-radius: 4px; padding: 2px 8px; }}"
                    f"QPushButton:hover {{ background: {theme.BLUE_HOVER}; }}"
                )
            else:
                btn.setStyleSheet(
                    f"QPushButton {{ background: {theme.BG}; color: {theme.SECONDARY};"
                    f" border: none; border-radius: 4px; padding: 2px 8px; }}"
                    f"QPushButton:hover {{ background: {theme.BORDER};"
                    f" color: {theme.TEXT}; }}"
                )

    # ── Public API ────────────────────────────────────────────────── #

    def set_value(self, value: str) -> None:
        if btn := self._buttons.get(value):
            btn.setChecked(True)
            self._refresh_styles()

    def current_value(self) -> str:
        checked = self._group.checkedButton()
        if checked is None:
            return self._values[0] if self._values else ""
        return next((v for v, b in self._buttons.items() if b is checked), "")
