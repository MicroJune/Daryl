"""Main TypeLess desktop window."""

from __future__ import annotations

import logging
import threading

import customtkinter as ctk

from typeless.asr.engine import ASREngine
from typeless.audio.recorder import AudioRecorder
from typeless.config import Config
from typeless.hotkeys import HotkeyManager, format_hotkey
from typeless.platform.windows import (
    TextInjectionTarget,
    capture_text_target,
    set_no_activate,
)

LOGGER = logging.getLogger(__name__)


class TypeLessApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title("TypeLess")
        self.geometry("320x260")
        self.resizable(False, False)
        self.attributes("-topmost", True)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self._config = Config.load()
        self._engine = ASREngine()
        self._recorder = AudioRecorder(sample_rate=ASREngine.SAMPLE_RATE)
        self._hotkeys = HotkeyManager(on_trigger=self._on_hotkey_triggered)
        self._text_target = TextInjectionTarget(hwnd=0)

        self._build_ui()
        self.after(200, self._apply_no_activate)
        self.after(0, self._load_engine)

    def _apply_no_activate(self) -> None:
        hwnds = {self.winfo_id(), self._get_frame_hwnd()}
        for hwnd in filter(None, hwnds):
            set_no_activate(hwnd)

    def _get_frame_hwnd(self) -> int:
        try:
            return int(self.wm_frame(), 16)
        except (ValueError, TypeError):
            return 0

    def _load_engine(self) -> None:
        self._engine.load_async(
            on_ready=lambda: self.after(0, self._on_engine_ready),
            on_error=lambda msg: self.after(0, lambda m=msg: self._on_engine_error(m)),
        )

    def _build_ui(self) -> None:
        self._status_lbl = ctk.CTkLabel(
            self,
            text="Loading model...",
            font=ctk.CTkFont(size=13),
        )
        self._status_lbl.pack(pady=(16, 4))

        self._textbox = ctk.CTkTextbox(
            self,
            height=100,
            width=280,
            wrap="word",
            font=ctk.CTkFont(size=12),
            state="disabled",
        )
        self._textbox.pack(padx=20, pady=(0, 10))

        self._record_btn = ctk.CTkButton(
            self,
            text="Start Recording",
            fg_color="#2d7a2d",
            hover_color="#3a9a3a",
            height=40,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._toggle_recording,
            state="disabled",
        )
        self._record_btn.pack(pady=(0, 8))

        self._build_hotkey_row()

    def _build_hotkey_row(self) -> None:
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(pady=(0, 14))

        ctk.CTkLabel(row, text="Hotkey:", font=ctk.CTkFont(size=11)).pack(
            side="left",
            padx=(0, 6),
        )
        self._hotkey_lbl = ctk.CTkLabel(
            row,
            text=format_hotkey(self._config.hotkey),
            font=ctk.CTkFont(size=11, weight="bold"),
            width=110,
            anchor="w",
        )
        self._hotkey_lbl.pack(side="left", padx=(0, 6))

        self._change_btn = ctk.CTkButton(
            row,
            text="Change",
            width=64,
            height=26,
            font=ctk.CTkFont(size=11),
            command=self._start_hotkey_capture,
        )
        self._change_btn.pack(side="left")

    def _on_engine_ready(self) -> None:
        self._set_status("Ready")
        self._record_btn.configure(state="normal")
        try:
            self._hotkeys.register(self._config.hotkey)
        except Exception as exc:
            LOGGER.exception("Failed to register hotkey")
            self._set_status(f"Hotkey unavailable: {exc}")

    def _on_engine_error(self, msg: str) -> None:
        LOGGER.error("Engine load failed: %s", msg)
        self._set_status("Model unavailable. Reinstall TypeLess.")

    def _start_hotkey_capture(self) -> None:
        self._change_btn.configure(state="disabled")
        self._record_btn.configure(state="disabled")
        self._set_status("Press a key combination...")
        self._hotkeys.unregister()
        self._hotkeys.capture_async(
            on_captured=lambda hk: self.after(
                0,
                lambda h=hk: self._finish_hotkey_capture(h),
            )
        )

    def _finish_hotkey_capture(self, hotkey: str) -> None:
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

    def _on_hotkey_triggered(self) -> None:
        self.after(0, self._toggle_recording)

    def _toggle_recording(self) -> None:
        if not self._recorder.recording:
            self._start_recording()
        else:
            self._stop_recording()

    def _start_recording(self) -> None:
        self._text_target = capture_text_target()
        self._recorder.start()
        self._record_btn.configure(
            text="Stop",
            fg_color="#7a2d2d",
            hover_color="#9a3a3a",
        )
        self._set_status("Recording...")
        self._set_text("")
        threading.Thread(target=self._record_loop, daemon=True).start()

    def _stop_recording(self) -> None:
        self._recorder.stop()
        self._record_btn.configure(state="disabled")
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
        )

    def _on_recording_error(self, exc: Exception) -> None:
        self._record_btn.configure(
            text="Start Recording",
            fg_color="#2d7a2d",
            hover_color="#3a9a3a",
            state="normal",
        )
        self._set_status(f"Recording failed: {exc}")

    def _finish(self, text: str) -> None:
        self._record_btn.configure(
            text="Start Recording",
            fg_color="#2d7a2d",
            hover_color="#3a9a3a",
            state="normal",
        )
        if text:
            self._set_text(text)
            self._set_status("Injecting...")
            self.after(150, lambda: self._inject(text))
        else:
            self._set_status("(nothing heard)")

    def _inject(self, text: str) -> None:
        if self._text_target.has_window:
            self._text_target.restore()
            self.after(80, lambda: self._do_inject(text))
        else:
            self._do_inject(text)

    def _do_inject(self, text: str) -> None:
        try:
            self._text_target.inject(text)
            self._set_status("Ready")
        except Exception as exc:
            LOGGER.exception("Text injection failed")
            self._set_status(f"Injection failed: {exc}")

    def _set_status(self, text: str) -> None:
        self._status_lbl.configure(text=text)

    def _set_text(self, text: str) -> None:
        self._textbox.configure(state="normal")
        self._textbox.delete("1.0", "end")
        if text:
            self._textbox.insert("1.0", text)
        self._textbox.configure(state="disabled")

    def _on_close(self) -> None:
        self._hotkeys.unregister()
        self.destroy()
