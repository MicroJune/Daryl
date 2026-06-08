"""Main TypeLess desktop window."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from typing import Any

import customtkinter as ctk

from typeless.asr.engine import SenseVoiceEngine
from typeless.audio.recorder import AudioRecorder
from typeless.config import Config
from typeless.hotkeys import HotkeyManager, format_hotkey
from typeless.format import apply as format_apply
from typeless.polish import Polisher
from typeless.sound import play_start, play_stop
from typeless.translation import Translator
from typeless.paths import bundle_root
from typeless.platform.windows import (
    TextInjectionTarget,
    apply_dark_titlebar,
    capture_text_target,
    clear_layered,
    clear_no_activate,
    set_layered_alpha,
    set_no_activate,
)

LOGGER = logging.getLogger(__name__)

# Apple-style dark palette
_BG = "#1c1c1e"
_SURFACE = "#2c2c2e"
_BORDER = "#3a3a3c"
_TEXT = "#ffffff"
_SECONDARY = "#8e8e93"
_BLUE = "#0a84ff"
_BLUE_HOVER = "#3a9eff"
_RED = "#ff453a"
_RED_HOVER = "#ff6961"
_GREEN = "#30d158"
_AMBER = "#ff9f0a"
# Key colour for pill-shaped compact window transparency (must not appear elsewhere in the UI)
_TRANSPARENT = "#010101"

# (internal_key, display_label, hover_tip) — add a new tuple here to add a format mode
_FORMAT_MODES: list[tuple[str, str, str]] = [
    ("normal",   "Normal",   "Normal — inject text as-is"),
    ("sentence", "Sentence", "Sentence — capitalize first letter, add period"),
    ("lower",    "lower",    "lower — convert all text to lowercase"),
    ("snake",    "snake_c",  "snake_case — spaces to underscores, all lowercase"),
    ("camel",    "camelC",   "camelCase — fuse words with capitals (e.g. myVariable)"),
]
_FORMAT_LABELS: dict[str, str] = {k: lbl for k, lbl, _  in _FORMAT_MODES}
_FORMAT_VALUES: dict[str, str] = {lbl: k  for k, lbl, _  in _FORMAT_MODES}
_FORMAT_TIPS:   list[str]       = [tip     for _,  _,  tip in _FORMAT_MODES]

_WIN_W = 300
_WIN_H = 300       # base window height (no hint showing)
_WIN_H_HINT = 322  # expanded height when a switch hint is visible


class TypeLessApp(ctk.CTk):
    def __init__(self, engine=None) -> None:
        super().__init__()
        self._set_window_icon()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title("TypeLess")
        self.geometry(f"{_WIN_W}x{_WIN_H}")
        self.resizable(False, False)
        self.configure(fg_color=_BG)
        self.attributes("-topmost", True)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self._config = Config.load()
        self._engine = engine if engine is not None else SenseVoiceEngine()
        self._recorder = AudioRecorder(sample_rate=self._engine.SAMPLE_RATE)
        self._hotkeys = HotkeyManager(on_trigger=self._on_hotkey_triggered)
        self._text_target = TextInjectionTarget()
        self._engine_loading = False
        self._start_on_ready = False
        self._is_compact = False
        self._settings_dialog: ctk.CTkToplevel | None = None
        self._drag_x = 0
        self._drag_y = 0
        self._hint_lbl: ctk.CTkLabel | None = None
        self._hint_hide_id: str | None = None

        self._build_ui()
        self.after(200, self._apply_no_activate)
        self.after(0, self._on_app_ready)
    
    def _set_window_icon(self) -> None:
        try:
            ico_path = bundle_root() / "src" / "img" / "typeless.ico"
            if not ico_path.exists():
                return
            self.wm_iconbitmap(str(ico_path))
        except Exception:
            LOGGER.debug("Failed to set window icon", exc_info=True)

    # ------------------------------------------------------------------ #
    #  WS_EX_NOACTIVATE management                                        #
    # ------------------------------------------------------------------ #

    def _apply_no_activate(self) -> None:
        hwnds = {self.winfo_id(), self._get_frame_hwnd()}
        for hwnd in filter(None, hwnds):
            set_no_activate(hwnd)
        if not getattr(self, "_no_activate_bindings_set", False):
            self.bind("<Unmap>", self._on_window_minimize)
            self.bind("<Map>", self._on_window_restore)
            self._no_activate_bindings_set = True

    def _on_window_minimize(self, _event: object) -> None:
        if self._is_compact:
            return
        hwnds = {self.winfo_id(), self._get_frame_hwnd()}
        for hwnd in filter(None, hwnds):
            clear_no_activate(hwnd)

    def _on_window_restore(self, _event: object) -> None:
        if self._is_compact:
            return
        self.after(50, self._apply_no_activate)

    def _get_frame_hwnd(self) -> int:
        try:
            return int(self.wm_frame(), 16)
        except (ValueError, TypeError):
            return 0

    # ------------------------------------------------------------------ #
    #  UI construction                                                     #
    # ------------------------------------------------------------------ #

    def _build_ui(self) -> None:
        self._main_frame = ctk.CTkFrame(self, fg_color="transparent")
        self._main_frame.pack(fill="both", expand=True)

        # Status row — spans full width; compact toggle sits on the right
        status_row = ctk.CTkFrame(self._main_frame, fg_color="transparent")
        status_row.pack(fill="x", padx=20, pady=(20, 0))

        ctk.CTkButton(
            status_row,
            text="◱",
            width=26,
            height=22,
            corner_radius=11,
            fg_color="transparent",
            border_width=1,
            border_color=_BORDER,
            text_color=_SECONDARY,
            hover_color=_SURFACE,
            font=ctk.CTkFont(family="Segoe UI", size=13),
            command=self._enter_compact_mode,
        ).pack(side="right")

        ctk.CTkButton(
            status_row,
            text="⚙",
            width=26,
            height=22,
            corner_radius=11,
            fg_color="transparent",
            border_width=1,
            border_color=_BORDER,
            text_color=_SECONDARY,
            hover_color=_SURFACE,
            font=ctk.CTkFont(family="Segoe UI", size=13),
            command=self._show_settings_dialog,
        ).pack(side="right", padx=(0, 4))

        self._status_dot = ctk.CTkLabel(
            status_row,
            text="●",
            font=ctk.CTkFont(size=9),
            text_color=_GREEN,
            width=14,
        )
        self._status_dot.pack(side="left", padx=(0, 5))

        self._status_lbl = ctk.CTkLabel(
            status_row,
            text="Ready to record",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=_SECONDARY,
        )
        self._status_lbl.pack(side="left")

        # Transcription display
        self._textbox = ctk.CTkTextbox(
            self._main_frame,
            height=76,
            width=260,
            fg_color=_SURFACE,
            border_width=1,
            border_color=_BORDER,
            text_color=_TEXT,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            corner_radius=10,
            state="disabled",
            wrap="word",
        )
        self._textbox.pack(padx=20, pady=(14, 0))

        # Record button — pill shape
        self._record_btn = ctk.CTkButton(
            self._main_frame,
            text="Start Recording",
            fg_color=_BLUE,
            hover_color=_BLUE_HOVER,
            text_color=_TEXT,
            height=46,
            width=260,
            corner_radius=23,
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            command=self._toggle_recording,
        )
        self._record_btn.pack(padx=20, pady=(14, 0))

        self._build_options_card()
        self._build_hidden_hotkey_widgets()
        self._build_compact_bar()

    def _build_hidden_hotkey_widgets(self) -> None:
        # _change_btn lives off-screen so its state (disabled during recording / capture)
        # can be managed uniformly alongside the settings-dialog's change button.
        _hidden = ctk.CTkFrame(self)
        self._change_btn = ctk.CTkButton(
            _hidden,
            text="Change",
            width=60,
            height=24,
            corner_radius=12,
            fg_color="transparent",
            border_width=1,
            border_color=_BORDER,
            text_color=_SECONDARY,
            hover_color=_SURFACE,
            font=ctk.CTkFont(family="Segoe UI", size=11),
            command=self._start_hotkey_capture,
        )

    def _build_options_card(self) -> None:
        card = ctk.CTkFrame(
            self._main_frame,
            fg_color=_SURFACE,
            corner_radius=12,
            border_width=1,
            border_color=_BORDER,
        )
        card.pack(fill="x", padx=20, pady=(12, 18))

        self._polish_switch = self._make_switch(
            card,
            text="Polish text",
            active=self._config.polish,
            command=self._on_polish_toggle,
        )
        self._polish_switch.pack(anchor="w", padx=14, pady=(10, 4))

        self._translate_switch = self._make_switch(
            card,
            text="Translate to English",
            active=self._config.translate,
            command=self._on_translate_toggle,
        )
        self._translate_switch.pack(anchor="w", padx=14, pady=(0, 10))

        self._hint_lbl = ctk.CTkLabel(
            card,
            text="",
            font=ctk.CTkFont(family="Segoe UI", size=10),
            text_color=_SECONDARY,
            anchor="w",
            wraplength=240,
        )
        # Not packed initially — appears dynamically on hover

        def _show_hint(text: str) -> None:
            if self._hint_hide_id is not None:
                self.after_cancel(self._hint_hide_id)
                self._hint_hide_id = None
            self._hint_lbl.configure(text=text)  # type: ignore[union-attr]
            if not self._hint_lbl.winfo_ismapped():  # type: ignore[union-attr]
                self._hint_lbl.pack(fill="x", padx=14, pady=(0, 10))  # type: ignore[union-attr]
                self.geometry(f"{_WIN_W}x{_WIN_H_HINT}")

        def _do_hide() -> None:
            self._hint_hide_id = None
            if self._hint_lbl and self._hint_lbl.winfo_ismapped():
                self._hint_lbl.pack_forget()
                self.geometry(f"{_WIN_W}x{_WIN_H}")

        def _attach_switch_hints() -> None:
            def _make_leave(sw: Any) -> Any:
                def _inner(e: Any) -> None:
                    wx, wy = sw.winfo_rootx(), sw.winfo_rooty()
                    ww, wh = sw.winfo_width(), sw.winfo_height()
                    if not (wx <= e.x_root < wx + ww and wy <= e.y_root < wy + wh):
                        self._hint_hide_id = self.after(80, _do_hide)
                return _inner

            def _bind(w: Any, tip: str, sw: Any) -> None:
                w.bind("<Enter>", lambda e, t=tip: _show_hint(t), add="+")
                w.bind("<Leave>", _make_leave(sw), add="+")
                for child in w.winfo_children():
                    _bind(child, tip, sw)

            _bind(
                self._polish_switch,
                "AI cleanup: removes filler words and fixes punctuation (requires API key)",
                self._polish_switch,
            )
            _bind(
                self._translate_switch,
                "Translates speech to English via Qwen API (requires API key)",
                self._translate_switch,
            )

        self.after(50, _attach_switch_hints)

    def _make_switch(
        self,
        parent: ctk.CTkFrame,
        text: str,
        active: bool,
        command: Any,
    ) -> ctk.CTkSwitch:
        sw = ctk.CTkSwitch(
            parent,
            text=text,
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=_SECONDARY,
            command=command,
            width=36,
            height=18,
            button_color=_BLUE,
            button_hover_color=_BLUE_HOVER,
            progress_color=_BLUE,
        )
        if active:
            sw.select()
        return sw

    def _on_polish_toggle(self) -> None:
        self._config.polish = bool(self._polish_switch.get())
        self._config.save()

    def _on_translate_toggle(self) -> None:
        self._config.translate = bool(self._translate_switch.get())
        self._config.save()

    def _show_settings_dialog(self) -> None:
        if self._settings_dialog is not None and self._settings_dialog.winfo_exists():
            self._settings_dialog.focus()
            return

        dialog = ctk.CTkToplevel(self)
        self._settings_dialog = dialog
        dialog.attributes("-alpha", 0.0)   # transparent from first WM map (CTkToplevel init)
        dialog.withdraw()
        dialog.title("Settings")
        dialog.resizable(False, False)
        dialog.attributes("-topmost", True)

        dw, dh = 320, 430
        x = self.winfo_x() + (self.winfo_width() - dw) // 2
        y = self.winfo_y() + (self.winfo_height() - dh) // 2
        dialog.geometry(f"{dw}x{dh}+{x}+{y}")

        def section_label(text: str, top_pad: int = 20) -> None:
            ctk.CTkLabel(
                dialog,
                text=text,
                font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
                text_color=_SECONDARY,
                anchor="w",
            ).pack(fill="x", padx=20, pady=(top_pad, 6))

        def card() -> ctk.CTkFrame:
            return ctk.CTkFrame(
                dialog,
                fg_color=_SURFACE,
                corner_radius=10,
                border_width=1,
                border_color=_BORDER,
            )

        # ── Hotkey ──────────────────────────────────────────────────── #
        section_label("HOTKEY")
        hotkey_card = card()
        hotkey_card.pack(fill="x", padx=20)

        inner = ctk.CTkFrame(hotkey_card, fg_color="transparent")
        inner.pack(fill="x", padx=14, pady=12)

        hotkey_lbl = ctk.CTkLabel(
            inner,
            text=format_hotkey(self._config.hotkey),
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=_TEXT,
            anchor="w",
        )
        hotkey_lbl.pack(side="left", fill="x", expand=True)

        def on_change_hotkey() -> None:
            hotkey_lbl.configure(text="Press a key...", text_color=_SECONDARY)
            change_btn.configure(state="disabled")
            dialog.grab_release()
            self._start_hotkey_capture(on_done=lambda: _after_capture())

        def _after_capture() -> None:
            if dialog.winfo_exists():
                hotkey_lbl.configure(
                    text=format_hotkey(self._config.hotkey),
                    text_color=_TEXT,
                )
                change_btn.configure(state="normal")
                dialog.grab_set()

        change_btn = ctk.CTkButton(
            inner,
            text="Change",
            width=70,
            height=28,
            corner_radius=14,
            fg_color="transparent",
            border_width=1,
            border_color=_BORDER,
            text_color=_SECONDARY,
            hover_color=_BG,
            font=ctk.CTkFont(family="Segoe UI", size=11),
            command=on_change_hotkey,
        )
        change_btn.pack(side="right")

        # ── Translation ──────────────────────────────────────────────── #
        section_label("TRANSLATION", top_pad=18)
        trans_card = card()
        trans_card.pack(fill="x", padx=20)

        ctk.CTkLabel(
            trans_card,
            text="DashScope API Key",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=_SECONDARY,
            anchor="w",
        ).pack(fill="x", padx=14, pady=(12, 4))

        api_entry = ctk.CTkEntry(
            trans_card,
            show="•",
            height=32,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            fg_color=_BG,
            border_color=_BORDER,
            text_color=_TEXT,
            placeholder_text="sk-...",
        )
        if self._config.dashscope_api_key:
            api_entry.insert(0, self._config.dashscope_api_key)
        api_entry.pack(fill="x", padx=14, pady=(0, 10))

        btn_row = ctk.CTkFrame(trans_card, fg_color="transparent")
        btn_row.pack(fill="x", padx=14, pady=(0, 12))

        def save_key() -> None:
            self._config.dashscope_api_key = api_entry.get().strip()
            self._config.save()
            dialog.destroy()

        def clear_key() -> None:
            api_entry.delete(0, "end")

        ctk.CTkButton(
            btn_row,
            text="Save",
            width=80,
            height=28,
            corner_radius=14,
            fg_color=_BLUE,
            hover_color=_BLUE_HOVER,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            command=save_key,
        ).pack(side="right")

        ctk.CTkButton(
            btn_row,
            text="Clear",
            width=70,
            height=28,
            corner_radius=14,
            fg_color="transparent",
            border_width=1,
            border_color=_BORDER,
            text_color=_SECONDARY,
            hover_color=_BG,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            command=clear_key,
        ).pack(side="right", padx=(0, 8))

        api_entry.bind("<Return>", lambda _e: save_key())

        # ── Format ───────────────────────────────────────────────────── #
        section_label("FORMAT — applied after transcription, independent of Polish", top_pad=18)
        fmt_card = card()
        fmt_card.pack(fill="x", padx=20)

        _fmt_values = list(_FORMAT_LABELS.values())
        _initial_idx = list(_FORMAT_LABELS.keys()).index(
            self._config.format_mode if self._config.format_mode in _FORMAT_LABELS else "normal"
        )

        desc_lbl = ctk.CTkLabel(
            fmt_card,
            text=_FORMAT_TIPS[_initial_idx],
            font=ctk.CTkFont(family="Segoe UI", size=10),
            text_color=_SECONDARY,
            anchor="w",
            wraplength=260,
        )
        desc_lbl.pack(fill="x", padx=14, pady=(10, 6))

        def on_format_change(lbl: str) -> None:
            self._config.format_mode = _FORMAT_VALUES.get(lbl, "normal")
            self._config.save()
            if lbl in _fmt_values:
                desc_lbl.configure(text=_FORMAT_TIPS[_fmt_values.index(lbl)])

        fmt_btn = ctk.CTkSegmentedButton(
            fmt_card,
            values=_fmt_values,
            font=ctk.CTkFont(family="Segoe UI", size=10),
            height=26,
            fg_color=_BG,
            selected_color=_BLUE,
            selected_hover_color=_BLUE_HOVER,
            unselected_color=_BG,
            unselected_hover_color=_BORDER,
            text_color=_SECONDARY,
            command=on_format_change,
        )
        fmt_btn.pack(fill="x", padx=14, pady=(0, 12))
        fmt_btn.set(_FORMAT_LABELS.get(self._config.format_mode, "Normal"))

        def _attach_hover() -> None:
            if not dialog.winfo_exists():
                return
            def _bind(w: Any, enter_cb: Any, leave_cb: Any) -> None:
                w.bind("<Enter>", enter_cb, add="+")
                w.bind("<Leave>", leave_cb, add="+")
                for child in w.winfo_children():
                    _bind(child, enter_cb, leave_cb)

            def _restore_desc() -> None:
                cur = _FORMAT_VALUES.get(fmt_btn.get(), "normal")
                i = list(_FORMAT_LABELS.keys()).index(cur) if cur in _FORMAT_LABELS else 0
                desc_lbl.configure(text=_FORMAT_TIPS[i])

            for val, seg in fmt_btn._buttons_dict.items():  # type: ignore[attr-defined]
                if val in _fmt_values:
                    idx = _fmt_values.index(val)
                    tip = _FORMAT_TIPS[idx]
                    _bind(
                        seg,
                        lambda e, t=tip: desc_lbl.configure(text=t),
                        lambda e: _restore_desc(),
                    )

        dialog.after(50, _attach_hover)

        # Reveal flash-free: deiconify while alpha=0 so CTk finishes painting
        # before the user sees anything, then snap alpha to 1.0.
        dialog.update_idletasks()
        try:
            dlg_hwnd = int(dialog.wm_frame(), 16)
        except (ValueError, TypeError):
            dlg_hwnd = 0
        if dlg_hwnd:
            apply_dark_titlebar(dlg_hwnd)
        dialog.deiconify()
        dialog.update()
        dialog.attributes("-alpha", 1.0)
        dialog.grab_set()
        dialog.focus()

    def _build_compact_bar(self) -> None:
        """Floating pill bar shown in compact mode — not packed until needed."""
        self._compact_bar = ctk.CTkFrame(
            self,
            fg_color=_BG,
            corner_radius=22,
            border_width=1,
            border_color=_BORDER,
        )

        self._compact_dot = ctk.CTkLabel(
            self._compact_bar,
            text="●",
            font=ctk.CTkFont(size=9),
            text_color=_GREEN,
            width=14,
        )
        self._compact_dot.pack(side="left", padx=(14, 4))

        self._compact_lbl = ctk.CTkLabel(
            self._compact_bar,
            text="Ready",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=_SECONDARY,
            anchor="w",
        )
        self._compact_lbl.pack(side="left", fill="x", expand=True)

        self._compact_record_btn = ctk.CTkButton(
            self._compact_bar,
            text="▶",
            width=30,
            height=30,
            corner_radius=15,
            fg_color=_BLUE,
            hover_color=_BLUE_HOVER,
            text_color=_TEXT,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            command=self._toggle_recording,
        )
        self._compact_record_btn.pack(side="left", padx=(0, 4))

        ctk.CTkButton(
            self._compact_bar,
            text="⤢",
            width=30,
            height=30,
            corner_radius=15,
            fg_color="transparent",
            hover_color=_SURFACE,
            border_width=1,
            border_color=_BORDER,
            text_color=_TEXT,
            font=ctk.CTkFont(family="Segoe UI", size=11),
            command=self._exit_compact_mode,
        ).pack(side="left", padx=(0, 4))

        ctk.CTkButton(
            self._compact_bar,
            text="✕",
            width=30,
            height=30,
            corner_radius=15,
            fg_color="transparent",
            hover_color=_RED,
            border_width=1,
            border_color=_BORDER,
            text_color=_TEXT,
            font=ctk.CTkFont(family="Segoe UI", size=11),
            command=self.destroy,
        ).pack(side="left", padx=(0, 10))

        for widget in (self._compact_bar, self._compact_dot, self._compact_lbl):
            widget.bind("<ButtonPress-1>", self._on_drag_start)
            widget.bind("<B1-Motion>", self._on_drag_motion)

    # ------------------------------------------------------------------ #
    #  Compact mode                                                        #
    # ------------------------------------------------------------------ #

    def _enter_compact_mode(self) -> None:
        self._is_compact = True
        # Dismiss hint cleanly so window is at base height before collapsing.
        if self._hint_hide_id is not None:
            self.after_cancel(self._hint_hide_id)
            self._hint_hide_id = None
        if self._hint_lbl and self._hint_lbl.winfo_ismapped():
            self._hint_lbl.pack_forget()
        x, y = self.winfo_x(), self.winfo_y()
        self._main_frame.pack_forget()
        self.overrideredirect(True)
        self.geometry(f"240x44+{x}+{y}")
        self.configure(fg_color=_TRANSPARENT)
        self.attributes("-transparentcolor", _TRANSPARENT)
        self._compact_bar.pack(fill="both", expand=True)
        self.after(100, self._apply_no_activate)

    def _exit_compact_mode(self) -> None:
        self._is_compact = False
        x, y = self.winfo_x(), self.winfo_y()
        self._compact_bar.pack_forget()
        self.withdraw()
        self.overrideredirect(False)
        self.attributes("-transparentcolor", "")
        self.update_idletasks()                      # ensure new frame hwnd is valid
        self.geometry(f"{_WIN_W}x{_WIN_H}+{x}+{y}")
        self.configure(fg_color=_BG)
        self._main_frame.pack(fill="both", expand=True)
        hwnd = self._get_frame_hwnd()
        if hwnd:
            set_layered_alpha(hwnd, 0)               # DWM level: fully invisible
            apply_dark_titlebar(hwnd)
        self.deiconify()
        self.update()                                # flush WM_PAINT/WM_ERASEBKGND while invisible
        if hwnd:
            clear_layered(hwnd)                      # reveal fully-rendered dark window
        self.after(200, self._apply_no_activate)

    def _on_drag_start(self, event: Any) -> None:
        self._drag_x = event.x
        self._drag_y = event.y

    def _on_drag_motion(self, event: Any) -> None:
        x = self.winfo_x() + (event.x - self._drag_x)
        y = self.winfo_y() + (event.y - self._drag_y)
        self.geometry(f"+{x}+{y}")

    # ------------------------------------------------------------------ #
    #  Helpers                                                             #
    # ------------------------------------------------------------------ #

    def _own_hwnds(self) -> set[int]:
        return {h for h in {self.winfo_id(), self._get_frame_hwnd()} if h}

    def _capture_target(self) -> TextInjectionTarget:
        target = capture_text_target()
        if target.foreground_hwnd in self._own_hwnds():
            LOGGER.warning("capture_text_target returned TypeLess own window, ignoring")
            return TextInjectionTarget()
        LOGGER.info(
            "Captured target: foreground_hwnd=%s focus_hwnd=%s",
            target.foreground_hwnd,
            target.focus_hwnd,
        )
        return target

    def _on_app_ready(self) -> None:
        try:
            self._hotkeys.register(self._config.hotkey)
        except Exception as exc:
            LOGGER.exception("Failed to register hotkey")
            self._set_status(f"Hotkey unavailable: {exc}")
        self._engine_loading = True
        self._engine.load_async(
            on_ready=lambda: self.after(0, self._on_engine_loaded),
            on_error=lambda msg: self.after(0, lambda m=msg: self._on_engine_preload_error(m)),
        )

    def _load_engine_for_recording(self) -> None:
        self._start_on_ready = True
        self._text_target = self._capture_target()
        self._set_text("")
        self._set_status("Preparing speech model...")
        self._record_btn.configure(state="disabled")
        self._compact_record_btn.configure(state="disabled")
        self._change_btn.configure(state="disabled")
        if self._engine_loading:
            return  # preload already running; intent registered above
        self._engine_loading = True
        self._engine.load_async(
            on_ready=lambda: self.after(0, self._on_engine_loaded),
            on_error=lambda msg: self.after(0, lambda m=msg: self._on_engine_error(m)),
        )

    def _on_engine_loaded(self) -> None:
        self._engine_loading = False
        self._change_btn.configure(state="normal")
        self._record_btn.configure(state="normal")
        self._compact_record_btn.configure(state="normal")
        if self._start_on_ready:
            self._start_on_ready = False
            self._start_recording(capture_target=False)
        else:
            self._set_status("Ready to record")

    def _on_engine_preload_error(self, msg: str) -> None:
        self._engine_loading = False
        LOGGER.warning("Engine preload failed: %s", msg)
        if self._start_on_ready:
            self._start_on_ready = False
            self._record_btn.configure(state="normal")
            self._compact_record_btn.configure(state="normal")
            self._change_btn.configure(state="normal")
            self._set_status(msg[:80])

    def _on_engine_error(self, msg: str) -> None:
        self._engine_loading = False
        self._start_on_ready = False
        LOGGER.error("Engine load failed: %s", msg)
        self._record_btn.configure(state="normal")
        self._compact_record_btn.configure(state="normal")
        self._change_btn.configure(state="normal")
        self._set_status(msg[:80])

    def _start_hotkey_capture(self, on_done: Callable[[], None] | None = None) -> None:
        self._change_btn.configure(state="disabled")
        self._record_btn.configure(state="disabled")
        self._compact_record_btn.configure(state="disabled")
        self._set_status("Press a key combination...")
        self._hotkeys.unregister()
        self._hotkeys.capture_async(
            on_captured=lambda hk: self.after(
                0,
                lambda h=hk: self._finish_hotkey_capture(h, on_done),
            ),
            on_blocked=lambda: self.after(
                0,
                lambda: self._set_status("Reserved by system — try another"),
            ),
        )

    def _finish_hotkey_capture(self, hotkey: str | None, on_done: Callable[[], None] | None = None) -> None:
        if hotkey is None:
            try:
                self._hotkeys.register(self._config.hotkey)
                self._set_status("Ready")
            except Exception as exc:
                LOGGER.exception("Failed to re-register hotkey after cancel")
                self._set_status(f"Hotkey unavailable: {exc}")
            self._change_btn.configure(state="normal")
            self._record_btn.configure(state="normal")
            self._compact_record_btn.configure(state="normal")
            if on_done:
                on_done()
            return
        self._config.hotkey = hotkey
        self._config.save()
        try:
            self._hotkeys.register(hotkey)
            self._set_status("Ready")
        except Exception as exc:
            LOGGER.exception("Failed to register captured hotkey")
            self._set_status(f"Hotkey unavailable: {exc}")
        self._change_btn.configure(state="normal")
        self._record_btn.configure(state="normal")
        self._compact_record_btn.configure(state="normal")
        if on_done:
            on_done()

    def _on_hotkey_triggered(self) -> None:
        self.after(0, self._toggle_recording)

    def _toggle_recording(self) -> None:
        if self._recorder.recording:
            self._stop_recording()
        elif self._engine.ready:
            self._start_recording()
        else:
            self._load_engine_for_recording()

    def _start_recording(self, capture_target: bool = True) -> None:
        if capture_target:
            self._text_target = self._capture_target()
        self._recorder.start()
        play_start()
        self._record_btn.configure(text="Stop", fg_color=_RED, hover_color=_RED_HOVER)
        self._compact_record_btn.configure(text="■", fg_color=_RED, hover_color=_RED_HOVER)
        self._change_btn.configure(state="disabled")
        self._set_status("Recording...")
        self._set_text("")
        threading.Thread(target=self._record_loop, daemon=True).start()

    def _stop_recording(self) -> None:
        self._recorder.stop()
        play_stop()
        self._record_btn.configure(state="disabled")
        self._compact_record_btn.configure(state="disabled")
        self._set_status("Processing...")

    def _record_loop(self) -> None:
        try:
            audio = self._recorder.record_until_stopped()
        except Exception as exc:
            LOGGER.exception("Recording failed")
            self.after(0, lambda e=exc: self._on_recording_error(e))
            return

        if audio.size == 0:
            self.after(0, lambda: self._finish(""))
            return

        self._engine.transcribe_async(
            audio=audio,
            on_result=lambda text: self.after(0, lambda t=text: self._on_transcribed(t)),
            on_error=lambda msg: self.after(0, lambda m=msg: self._on_transcription_error(m)),
        )

    def _on_transcribed(self, text: str) -> None:
        """Called on the main thread after ASR completes.

        Builds a processing pipeline from the current config and runs the
        text through each enabled step before injecting.

        Pipeline order: Polish → Translate → Finish
        Adding a new step: create a processor with process_async(text, on_result, on_error),
        add a config flag, and append a (status, processor) entry below.
        """
        api_key = self._config.dashscope_api_key
        pipeline: list[tuple[str, Any]] = []

        if self._config.polish and api_key:
            pipeline.append(("Polishing...", Polisher(api_key, self._config.polish_model)))
        if self._config.translate and api_key:
            pipeline.append(("Translating...", Translator(api_key, self._config.translate_model)))

        self._run_pipeline(text, pipeline)

    def _run_pipeline(self, text: str, steps: list[tuple[str, Any]]) -> None:
        """Advance to the next pipeline step, or call _finish when all steps are done."""
        if not steps or not text:
            self._finish(text)
            return

        status, processor = steps[0]
        remaining = steps[1:]
        self._set_status(status)
        processor.process_async(
            text=text,
            on_result=lambda t: self.after(0, lambda r=t: self._run_pipeline(r, remaining)),
            on_error=lambda m: self.after(0, lambda msg=m: self._on_pipeline_error(msg, status)),
        )

    def _reset_record_ui(self) -> None:
        self._record_btn.configure(text="Start Recording", fg_color=_BLUE, hover_color=_BLUE_HOVER, state="normal")
        self._compact_record_btn.configure(text="▶", fg_color=_BLUE, hover_color=_BLUE_HOVER, state="normal")
        self._change_btn.configure(state="normal")

    def _on_pipeline_error(self, msg: str, step: str) -> None:
        self._reset_record_ui()
        label = step.rstrip(".").lower()
        self._set_status(f"{label} failed: {msg[:55]}")

    def _on_transcription_error(self, msg: str) -> None:
        self._reset_record_ui()
        self._set_status(f"Transcription failed: {msg[:60]}")

    def _on_recording_error(self, exc: Exception) -> None:
        self._reset_record_ui()
        self._set_status(f"Recording failed: {exc}")

    def _finish(self, text: str) -> None:
        self._reset_record_ui()
        if text:
            text = format_apply(text, self._config.format_mode)
            self._set_text(text)
            self._set_status("Injecting...")
            self.after(150, lambda: self._inject(text))
        else:
            self._set_status("(nothing heard)")

    def _inject(self, text: str) -> None:
        if not self._text_target.has_window:
            LOGGER.warning("No valid target window captured, skipping injection")
            self._set_status("No target – place cursor in another window first")
            return
        if self._text_target.focus_hwnd:
            LOGGER.info("PostMessage to focus_hwnd=%s", self._text_target.focus_hwnd)
            self._do_inject(text)
        else:
            LOGGER.info("Restoring foreground to %s", self._text_target.foreground_hwnd)
            self._text_target.restore()
            self.after(80, lambda: self._do_inject(text))

    def _do_inject(self, text: str) -> None:
        try:
            self._text_target.inject(text)
            self._set_status("Ready")
        except Exception as exc:
            LOGGER.exception("Text injection failed")
            self._set_status(f"Injection failed: {exc}")

    def _set_status(self, text: str) -> None:
        self._status_lbl.configure(text=text)
        tl = text.lower()
        if "recording" in tl:
            dot = _RED
        elif any(kw in tl for kw in ("process", "inject", "prepar", "loading", "press", "reserved", "polish", "translat")):
            dot = _AMBER
        elif "fail" in tl or "error" in tl or "unavailable" in tl or "no target" in tl:
            dot = _RED
        elif "ready" in tl:
            dot = _GREEN
        else:
            dot = _SECONDARY
        self._status_dot.configure(text_color=dot)
        short = text if len(text) <= 16 else text[:15] + "…"
        self._compact_lbl.configure(text=short)
        self._compact_dot.configure(text_color=dot)

    def _set_text(self, text: str) -> None:
        self._textbox.configure(state="normal")
        self._textbox.delete("1.0", "end")
        if text:
            self._textbox.insert("1.0", text)
        self._textbox.configure(state="disabled")

    def _on_close(self) -> None:
        self._hotkeys.unregister()
        self.destroy()
