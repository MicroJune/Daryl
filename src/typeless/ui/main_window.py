"""Main TypeLess desktop window."""

from __future__ import annotations

import logging
import threading
from typing import Any

import customtkinter as ctk

from typeless.asr.engine import SenseVoiceEngine
from typeless.audio.recorder import AudioRecorder
from typeless.config import Config
from typeless.hotkeys import HotkeyManager, format_hotkey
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


class TypeLessApp(ctk.CTk):
    def __init__(self, engine=None) -> None:
        super().__init__()
        self._set_window_icon()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title("TypeLess")
        self.geometry("300x240")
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
        self._drag_x = 0
        self._drag_y = 0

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
        status_row.pack(fill="x", padx=20, pady=(18, 0))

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
        self._textbox.pack(padx=20, pady=(12, 0))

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
        self._record_btn.pack(padx=20, pady=(12, 0))

        self._build_hotkey_row()
        self._build_compact_bar()

    def _build_hotkey_row(self) -> None:
        row = ctk.CTkFrame(self._main_frame, fg_color="transparent")
        row.pack(pady=(10, 14))

        ctk.CTkLabel(
            row,
            text="Hotkey",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=_SECONDARY,
        ).pack(side="left", padx=(0, 5))

        self._hotkey_lbl = ctk.CTkLabel(
            row,
            text=format_hotkey(self._config.hotkey),
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color=_TEXT,
            width=100,
            anchor="w",
        )
        self._hotkey_lbl.pack(side="left", padx=(0, 8))

        self._change_btn = ctk.CTkButton(
            row,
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
        self._change_btn.pack(side="left")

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
            text_color=_SECONDARY,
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
            hover_color=_SURFACE,
            border_width=1,
            border_color=_BORDER,
            text_color=_SECONDARY,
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
        self.geometry(f"300x240+{x}+{y}")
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
        if self._engine_loading:
            # Preload already running — register intent and update UI
            self._start_on_ready = True
            self._text_target = self._capture_target()
            self._set_text("")
            self._set_status("Preparing speech model...")
            self._record_btn.configure(state="disabled")
            self._compact_record_btn.configure(state="disabled")
            self._change_btn.configure(state="disabled")
            return

        self._engine_loading = True
        self._start_on_ready = True
        self._text_target = self._capture_target()
        self._set_text("")
        self._set_status("Preparing speech model...")
        self._record_btn.configure(state="disabled")
        self._compact_record_btn.configure(state="disabled")
        self._change_btn.configure(state="disabled")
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

    def _start_hotkey_capture(self) -> None:
        self._change_btn.configure(state="disabled")
        self._record_btn.configure(state="disabled")
        self._compact_record_btn.configure(state="disabled")
        self._set_status("Press a key combination...")
        self._hotkeys.unregister()
        self._hotkeys.capture_async(
            on_captured=lambda hk: self.after(
                0,
                lambda h=hk: self._finish_hotkey_capture(h),
            ),
            on_blocked=lambda: self.after(
                0,
                lambda: self._set_status("Reserved by system — try another"),
            ),
        )

    def _finish_hotkey_capture(self, hotkey: str | None) -> None:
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
            return
        self._config.hotkey = hotkey
        self._config.save()
        self._hotkey_lbl.configure(text=format_hotkey(hotkey))
        try:
            self._hotkeys.register(hotkey)
            self._set_status("Ready")
        except Exception as exc:
            LOGGER.exception("Failed to register captured hotkey")
            self._set_status(f"Hotkey unavailable: {exc}")
        self._change_btn.configure(state="normal")
        self._record_btn.configure(state="normal")
        self._compact_record_btn.configure(state="normal")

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
        self._record_btn.configure(text="Stop", fg_color=_RED, hover_color=_RED_HOVER)
        self._compact_record_btn.configure(text="■", fg_color=_RED, hover_color=_RED_HOVER)
        self._change_btn.configure(state="disabled")
        self._set_status("Recording...")
        self._set_text("")
        threading.Thread(target=self._record_loop, daemon=True).start()

    def _stop_recording(self) -> None:
        self._recorder.stop()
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
            on_result=lambda text: self.after(0, lambda t=text: self._finish(t)),
            on_error=lambda msg: self.after(0, lambda m=msg: self._on_transcription_error(m)),
        )

    def _on_transcription_error(self, msg: str) -> None:
        self._record_btn.configure(
            text="Start Recording", fg_color=_BLUE, hover_color=_BLUE_HOVER, state="normal"
        )
        self._compact_record_btn.configure(
            text="▶", fg_color=_BLUE, hover_color=_BLUE_HOVER, state="normal"
        )
        self._change_btn.configure(state="normal")
        self._set_status(f"Transcription failed: {msg[:60]}")

    def _on_recording_error(self, exc: Exception) -> None:
        self._record_btn.configure(
            text="Start Recording", fg_color=_BLUE, hover_color=_BLUE_HOVER, state="normal"
        )
        self._compact_record_btn.configure(
            text="▶", fg_color=_BLUE, hover_color=_BLUE_HOVER, state="normal"
        )
        self._change_btn.configure(state="normal")
        self._set_status(f"Recording failed: {exc}")

    def _finish(self, text: str) -> None:
        self._record_btn.configure(
            text="Start Recording", fg_color=_BLUE, hover_color=_BLUE_HOVER, state="normal"
        )
        self._compact_record_btn.configure(
            text="▶", fg_color=_BLUE, hover_color=_BLUE_HOVER, state="normal"
        )
        self._change_btn.configure(state="normal")
        if text:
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
        elif "process" in tl or "inject" in tl or "prepar" in tl or "loading" in tl or "press" in tl or "reserved" in tl:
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
