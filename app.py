#!/usr/bin/env python3
"""TypeLess — Global-hotkey push-to-talk that injects transcribed text at the cursor.

Requirements: Windows only. Run with: uv run app.py
"""

import ctypes
import json
import os
import re
import sys
import threading
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable

# Must be set before funasr / modelscope are imported so the cache lands
# inside the project directory rather than the user's home folder.
_CACHE_DIR = Path(__file__).parent / ".cache"
_CACHE_DIR.mkdir(exist_ok=True)
os.environ["MODELSCOPE_CACHE"] = str(_CACHE_DIR)

import customtkinter as ctk
import keyboard
import mouse as _mouse
import numpy as np
import sounddevice as sd

if sys.platform != "win32":
    sys.exit("[ERROR] TypeLess only runs on Windows.")


# ══════════════════════════════════════════════════════════════════════════════
# Config
# ══════════════════════════════════════════════════════════════════════════════

_CONFIG_FILE = Path(__file__).parent / "config.json"


@dataclass
class Config:
    """Persisted user settings."""

    hotkey: str = "ctrl+shift+space"

    @classmethod
    def load(cls) -> "Config":
        if _CONFIG_FILE.exists():
            try:
                data = json.loads(_CONFIG_FILE.read_text(encoding="utf-8"))
                known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
                return cls(**known)
            except Exception:
                pass
        return cls()

    def save(self) -> None:
        _CONFIG_FILE.write_text(
            json.dumps(asdict(self), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )


# ══════════════════════════════════════════════════════════════════════════════
# Win32 helpers
# ══════════════════════════════════════════════════════════════════════════════

_GWL_EXSTYLE       = -20
_WS_EX_NOACTIVATE  = 0x08000000
_KEYEVENTF_UNICODE = 0x0004
_KEYEVENTF_KEYUP   = 0x0002


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk",         ctypes.c_ushort),
        ("wScan",       ctypes.c_ushort),
        ("dwFlags",     ctypes.c_ulong),
        ("time",        ctypes.c_ulong),
        ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
    ]


class _INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("ki", _KEYBDINPUT)]
    _anonymous_ = ("_u",)
    _fields_    = [("type", ctypes.c_ulong), ("_u", _U)]


def _win32_inject_text(text: str) -> None:
    """Send *text* as Unicode key events to the window that holds keyboard focus."""
    events: list[_INPUT] = []
    for ch in text:
        code = ord(ch)
        for flags in (_KEYEVENTF_UNICODE, _KEYEVENTF_UNICODE | _KEYEVENTF_KEYUP):
            inp = _INPUT()
            inp.type       = 1  # INPUT_KEYBOARD
            inp.ki.wVk     = 0
            inp.ki.wScan   = code
            inp.ki.dwFlags = flags
            inp.ki.time    = 0
            inp.ki.dwExtraInfo = ctypes.pointer(ctypes.c_ulong(0))
            events.append(inp)
    arr = (_INPUT * len(events))(*events)
    ctypes.windll.user32.SendInput(len(events), arr, ctypes.sizeof(_INPUT))


def _win32_set_no_activate(hwnd: int) -> None:
    style = ctypes.windll.user32.GetWindowLongW(hwnd, _GWL_EXSTYLE)
    ctypes.windll.user32.SetWindowLongW(hwnd, _GWL_EXSTYLE, style | _WS_EX_NOACTIVATE)


def _win32_restore_foreground(hwnd: int) -> None:
    ctypes.windll.user32.AllowSetForegroundWindow(0xFFFFFFFF)
    ctypes.windll.user32.SetForegroundWindow(hwnd)


# ══════════════════════════════════════════════════════════════════════════════
# ASR Engine
# ══════════════════════════════════════════════════════════════════════════════

_SENSE_TAG_RE = re.compile(r"<\|[^|]+\|>")


def _strip_sense_tags(text: str) -> str:
    """Remove SenseVoice metadata tags such as <|zh|> or <|HAPPY|>."""
    return _SENSE_TAG_RE.sub("", text).strip()


class ASREngine:
    """Loads FunASR / SenseVoiceSmall and runs transcription off the UI thread."""

    MODEL_ID    = "iic/SenseVoiceSmall"
    SAMPLE_RATE = 16_000

    # Local cache path where model weights + model.py are stored.
    _LOCAL_PATH = _CACHE_DIR / "models" / "iic" / "SenseVoiceSmall"

    def __init__(self) -> None:
        self._model: Any = None  # funasr.AutoModel, set after load_async completes

    @property
    def ready(self) -> bool:
        return self._model is not None

    def load_async(
        self,
        on_ready: Callable[[], None],
        on_error: Callable[[str], None],
    ) -> None:
        threading.Thread(
            target=self._load, args=(on_ready, on_error), daemon=True
        ).start()

    def transcribe_async(
        self,
        audio: np.ndarray,
        on_result: Callable[[str], None],
    ) -> None:
        threading.Thread(
            target=self._transcribe, args=(audio, on_result), daemon=True
        ).start()

    # ── private ────────────────────────────────────────────────────────────────

    def _load(
        self,
        on_ready: Callable[[], None],
        on_error: Callable[[str], None],
    ) -> None:
        try:
            try:
                import torch
                device = "cuda" if torch.cuda.is_available() else "cpu"
            except ImportError:
                device = "cpu"

            from funasr import AutoModel

            # Use the local path when model files are present so the app
            # works fully offline.  Fall back to the remote ID on first run.
            model_source = (
                str(self._LOCAL_PATH)
                if (self._LOCAL_PATH / "model.pt").exists()
                else self.MODEL_ID
            )
            self._model = AutoModel(
                model=model_source,
                disable_update=True,
                device=device,
            )
            on_ready()
        except Exception as exc:
            on_error(str(exc))

    def _transcribe(
        self,
        audio: np.ndarray,
        on_result: Callable[[str], None],
    ) -> None:
        try:
            results = self._model.generate(
                input=audio,
                cache={},
                language="auto",
                use_itn=True,
                batch_size_s=60,
            )
            raw = results[0]["text"] if results else ""
            on_result(_strip_sense_tags(raw))
        except Exception as exc:
            print(f"[ASREngine] Transcription error: {exc}")
            on_result("")


# ══════════════════════════════════════════════════════════════════════════════
# Hotkey Manager
# ══════════════════════════════════════════════════════════════════════════════

_MOUSE_PREFIX = "mouse:"

# Human-readable labels for mouse button hotkeys.
_MOUSE_LABELS: dict[str, str] = {
    "mouse:left":   "Mouse Left",
    "mouse:right":  "Mouse Right",
    "mouse:middle": "Mouse Middle",
    "mouse:x":      "Mouse X1",
    "mouse:x2":     "Mouse X2",
}


def format_hotkey(hotkey: str) -> str:
    """Return a display-friendly label for any hotkey string."""
    return _MOUSE_LABELS.get(hotkey, hotkey)


class HotkeyManager:
    """Manages one global hotkey — either a keyboard combo or a mouse button.

    Hotkey string format
    --------------------
    Keyboard : standard `keyboard` library notation, e.g. ``"ctrl+shift+space"``
    Mouse    : ``"mouse:<button>"`` where button is one of
               left, right, middle, x (X1), x2 (X2)
    """

    def __init__(self, on_trigger: Callable[[], None]) -> None:
        self._on_trigger  = on_trigger
        self._current: str = ""
        self._mouse_hook: Any = None  # stored callback reference for unhook

    @property
    def current(self) -> str:
        return self._current

    # ── Public API ─────────────────────────────────────────────────────────────

    def register(self, hotkey: str) -> None:
        """Register *hotkey*, replacing the previously registered one."""
        self.unregister()
        self._current = hotkey
        if hotkey.startswith(_MOUSE_PREFIX):
            self._register_mouse(hotkey[len(_MOUSE_PREFIX):])
        elif hotkey:
            keyboard.add_hotkey(hotkey, self._on_trigger, suppress=True)

    def unregister(self) -> None:
        if not self._current:
            return
        if self._current.startswith(_MOUSE_PREFIX):
            if self._mouse_hook is not None:
                try:
                    _mouse.unhook(self._mouse_hook)
                except Exception:
                    pass
                self._mouse_hook = None
        else:
            try:
                keyboard.remove_hotkey(self._current)
            except Exception:
                pass
        self._current = ""

    def capture_async(self, on_captured: Callable[[str], None]) -> None:
        """Listen for the next keyboard combo or mouse button press in the background.

        Whichever input arrives first is passed to *on_captured* and both
        listeners are torn down.
        """
        done = threading.Event()

        def finish(value: str) -> None:
            if not done.is_set():
                done.set()
                on_captured(value)

        def capture_keyboard() -> None:
            hotkey = keyboard.read_hotkey(suppress=True)
            finish(hotkey)

        def capture_mouse() -> None:
            def on_event(event: Any) -> None:
                if (isinstance(event, _mouse.ButtonEvent)
                        and event.event_type == _mouse.DOWN):
                    finish(f"{_MOUSE_PREFIX}{event.button}")
            hook = _mouse.hook(on_event)
            done.wait()
            try:
                _mouse.unhook(hook)
            except Exception:
                pass

        threading.Thread(target=capture_keyboard, daemon=True).start()
        threading.Thread(target=capture_mouse, daemon=True).start()

    # ── Private ────────────────────────────────────────────────────────────────

    def _register_mouse(self, button: str) -> None:
        def on_event(event: Any) -> None:
            if (isinstance(event, _mouse.ButtonEvent)
                    and event.event_type == _mouse.DOWN
                    and event.button == button):
                self._on_trigger()
        self._mouse_hook = on_event
        _mouse.hook(on_event)


# ══════════════════════════════════════════════════════════════════════════════
# App (UI only — delegates all logic to the classes above)
# ══════════════════════════════════════════════════════════════════════════════

class TypeLessApp(ctk.CTk):

    def __init__(self) -> None:
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title("TypeLess")
        self.geometry("320x260")
        self.resizable(False, False)
        self.attributes("-topmost", True)

        self._config    = Config.load()
        self._engine    = ASREngine()
        self._hotkeys   = HotkeyManager(on_trigger=self._on_hotkey_triggered)

        self._recording    = False
        self._audio_buf:  list[np.ndarray] = []
        self._target_hwnd: int = 0

        self._build_ui()
        self.after(200, self._apply_no_activate)
        self.after(0, self._load_engine)

    # ── Startup ────────────────────────────────────────────────────────────────

    def _apply_no_activate(self) -> None:
        """Prevent clicking our window from stealing keyboard focus."""
        hwnds = {self.winfo_id(), self._get_frame_hwnd()}
        for hwnd in filter(None, hwnds):
            _win32_set_no_activate(hwnd)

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

    # ── UI construction ────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        self._status_lbl = ctk.CTkLabel(
            self, text="Loading model…", font=ctk.CTkFont(size=13),
        )
        self._status_lbl.pack(pady=(16, 4))

        self._textbox = ctk.CTkTextbox(
            self, height=100, width=280, wrap="word",
            font=ctk.CTkFont(size=12), state="disabled",
        )
        self._textbox.pack(padx=20, pady=(0, 10))

        self._record_btn = ctk.CTkButton(
            self,
            text="● Start Recording",
            fg_color="#2d7a2d", hover_color="#3a9a3a",
            height=40, font=ctk.CTkFont(size=13, weight="bold"),
            command=self._toggle_recording,
            state="disabled",
        )
        self._record_btn.pack(pady=(0, 8))

        self._build_hotkey_row()

    def _build_hotkey_row(self) -> None:
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(pady=(0, 14))

        ctk.CTkLabel(row, text="Hotkey:", font=ctk.CTkFont(size=11)).pack(
            side="left", padx=(0, 6)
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
            width=64, height=26,
            font=ctk.CTkFont(size=11),
            command=self._start_hotkey_capture,
        )
        self._change_btn.pack(side="left")

    # ── Engine events ──────────────────────────────────────────────────────────

    def _on_engine_ready(self) -> None:
        self._set_status("Ready")
        self._record_btn.configure(state="normal")
        self._hotkeys.register(self._config.hotkey)

    def _on_engine_error(self, msg: str) -> None:
        self._set_status(f"⚠ {msg[:55]}")
        print(f"[Engine] Load failed: {msg}")

    # ── Hotkey capture ─────────────────────────────────────────────────────────

    def _start_hotkey_capture(self) -> None:
        self._change_btn.configure(state="disabled")
        self._record_btn.configure(state="disabled")
        self._set_status("Press a key combination…")
        self._hotkeys.unregister()
        self._hotkeys.capture_async(
            on_captured=lambda hk: self.after(0, lambda h=hk: self._finish_hotkey_capture(h))
        )

    def _finish_hotkey_capture(self, hotkey: str) -> None:
        self._config.hotkey = hotkey
        self._config.save()
        self._hotkey_lbl.configure(text=format_hotkey(hotkey))
        self._hotkeys.register(hotkey)
        self._change_btn.configure(state="normal")
        self._record_btn.configure(state="normal")
        self._set_status("Ready")

    # ── Recording ──────────────────────────────────────────────────────────────

    def _on_hotkey_triggered(self) -> None:
        """Called from the keyboard library thread — forward to the UI thread."""
        self.after(0, self._toggle_recording)

    def _toggle_recording(self) -> None:
        if not self._recording:
            self._start_recording()
        else:
            self._stop_recording()

    def _start_recording(self) -> None:
        # GetForegroundWindow is reliable here because WS_EX_NOACTIVATE
        # prevents our button click from changing the foreground window.
        self._target_hwnd = ctypes.windll.user32.GetForegroundWindow()
        self._recording = True
        self._audio_buf.clear()
        self._record_btn.configure(
            text="■ Stop", fg_color="#7a2d2d", hover_color="#9a3a3a",
        )
        self._set_status("Recording…")
        self._set_text("")
        threading.Thread(target=self._record_loop, daemon=True).start()

    def _stop_recording(self) -> None:
        self._recording = False
        self._record_btn.configure(state="disabled")
        self._set_status("Processing…")

    def _record_loop(self) -> None:
        with sd.RawInputStream(
            samplerate=ASREngine.SAMPLE_RATE,
            blocksize=4096,
            dtype="int16",
            channels=1,
        ) as stream:
            while self._recording:
                data, _ = stream.read(4096)
                chunk = (
                    np.frombuffer(bytes(data), dtype=np.int16).astype(np.float32)
                    / 32768.0
                )
                self._audio_buf.append(chunk)

        if not self._audio_buf:
            self.after(0, lambda: self._finish(""))
            return

        audio = np.concatenate(self._audio_buf)
        self._engine.transcribe_async(
            audio=audio,
            on_result=lambda text: self.after(0, lambda t=text: self._finish(t)),
        )

    def _finish(self, text: str) -> None:
        self._record_btn.configure(
            text="● Start Recording",
            fg_color="#2d7a2d", hover_color="#3a9a3a",
            state="normal",
        )
        if text:
            self._set_text(text)
            self._set_status("Injecting…")
            self.after(150, lambda: self._inject(text))
        else:
            self._set_status("(nothing heard)")

    # ── Text injection ─────────────────────────────────────────────────────────

    def _inject(self, text: str) -> None:
        if self._target_hwnd:
            _win32_restore_foreground(self._target_hwnd)
            # Brief pause so the OS can complete the focus transition.
            self.after(80, lambda: self._do_inject(text))
        else:
            self._do_inject(text)

    def _do_inject(self, text: str) -> None:
        _win32_inject_text(text)
        self._set_status("Ready")

    # ── UI helpers ─────────────────────────────────────────────────────────────

    def _set_status(self, text: str) -> None:
        self._status_lbl.configure(text=text)

    def _set_text(self, text: str) -> None:
        self._textbox.configure(state="normal")
        self._textbox.delete("1.0", "end")
        if text:
            self._textbox.insert("1.0", text)
        self._textbox.configure(state="disabled")


# ══════════════════════════════════════════════════════════════════════════════
# Entry point
# ══════════════════════════════════════════════════════════════════════════════

def main() -> None:
    TypeLessApp().mainloop()


if __name__ == "__main__":
    main()
