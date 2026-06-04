#!/usr/bin/env python3
"""TypeLess - Click to record, text is injected at the cursor.

Requires Windows. Run with: uv run app.py
"""

import ctypes
import json
import sys
import threading
from pathlib import Path

import customtkinter as ctk
import sounddevice as sd
import vosk

if sys.platform != "win32":
    print("[ERROR] This app runs on Windows only.")
    sys.exit(1)

SAMPLE_RATE = 16000

MODELS = {
    "EN": {
        "path": Path(__file__).parent / "model",
        "sep": " ",
        "url": "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip",
    },
    "ZH": {
        "path": Path(__file__).parent / "model-cn",
        "sep": "",
        "url": "https://alphacephei.com/vosk/models/vosk-model-small-cn-0.22.zip",
    },
}

# ── Win32 keyboard injection ───────────────────────────────────────────────────

_GWL_EXSTYLE      = -20
_WS_EX_NOACTIVATE = 0x08000000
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
    _fields_ = [("type", ctypes.c_ulong), ("_u", _U)]


def _inject_text(text: str) -> None:
    """Send Unicode text to whichever window currently has keyboard focus."""
    events = []
    for ch in text:
        code = ord(ch)
        for flags in (_KEYEVENTF_UNICODE, _KEYEVENTF_UNICODE | _KEYEVENTF_KEYUP):
            inp = _INPUT()
            inp.type = 1  # INPUT_KEYBOARD
            inp.ki.wVk = 0
            inp.ki.wScan = code
            inp.ki.dwFlags = flags
            inp.ki.time = 0
            inp.ki.dwExtraInfo = ctypes.pointer(ctypes.c_ulong(0))
            events.append(inp)
    Array = _INPUT * len(events)
    ctypes.windll.user32.SendInput(len(events), Array(*events), ctypes.sizeof(_INPUT))


# ── App ────────────────────────────────────────────────────────────────────────

class TypeLessApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title("TypeLess")
        self.geometry("320x270")
        self.resizable(False, False)
        self.attributes("-topmost", True)

        self._recording = False
        self._model: vosk.Model | None = None
        self._lang = "EN"

        self._build_ui()
        self.after(200, self._apply_no_activate)
        self.after(0, self._load_model_async)

    def _apply_no_activate(self):
        try:
            hwnd = int(self.wm_frame(), 16)
        except (ValueError, TypeError):
            hwnd = ctypes.windll.user32.FindWindowW(None, "TypeLess")
        if hwnd:
            style = ctypes.windll.user32.GetWindowLongW(hwnd, _GWL_EXSTYLE)
            ctypes.windll.user32.SetWindowLongW(hwnd, _GWL_EXSTYLE, style | _WS_EX_NOACTIVATE)

    def _build_ui(self):
        self._lang_btn = ctk.CTkSegmentedButton(
            self,
            values=["EN", "ZH"],
            command=self._on_lang_change,
            font=ctk.CTkFont(size=12, weight="bold"),
            width=120,
            height=28,
        )
        self._lang_btn.set("EN")
        self._lang_btn.pack(pady=(12, 0))

        self._status = ctk.CTkLabel(self, text="Loading model…", font=ctk.CTkFont(size=13))
        self._status.pack(pady=(6, 6))

        self._textbox = ctk.CTkTextbox(
            self, height=100, width=280, wrap="word",
            font=ctk.CTkFont(size=12), state="disabled",
        )
        self._textbox.pack(padx=20, pady=(0, 10))

        self._btn = ctk.CTkButton(
            self,
            text="● Start Recording",
            fg_color="#2d7a2d",
            hover_color="#3a9a3a",
            height=40,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._toggle,
            state="disabled",
        )
        self._btn.pack(pady=(0, 16))

    # ── Language switch ────────────────────────────────────────────────────────

    def _on_lang_change(self, lang: str):
        if lang == self._lang:
            return
        self._lang = lang
        self._model = None
        self._btn.configure(state="disabled")
        self._status.configure(text="Loading model…")
        self._set_text("")
        self._load_model_async()

    # ── Model loading ──────────────────────────────────────────────────────────

    def _load_model_async(self):
        lang = self._lang

        def _load():
            cfg = MODELS[lang]
            model_path = cfg["path"]
            if not model_path.exists():
                self.after(0, lambda: self._status.configure(
                    text=f"⚠ {lang} model not found (see console)"
                ))
                print(f"\n[ERROR] Model not found at {model_path}")
                print(f"Download: {cfg['url']}")
                print(f"Extract to: {model_path}\n")
                return
            vosk.SetLogLevel(-1)
            model = vosk.Model(str(model_path))
            # Only apply if language hasn't changed while loading
            if self._lang == lang:
                self._model = model
                self.after(0, lambda: (
                    self._status.configure(text="Ready"),
                    self._btn.configure(state="normal"),
                ))

        threading.Thread(target=_load, daemon=True).start()

    # ── Recording ──────────────────────────────────────────────────────────────

    def _toggle(self):
        if not self._recording:
            self._recording = True
            self._btn.configure(text="■ Stop", fg_color="#7a2d2d", hover_color="#9a3a3a")
            self._status.configure(text="Recording…")
            self._set_text("")
            threading.Thread(target=self._record_thread, daemon=True).start()
        else:
            self._recording = False
            self._btn.configure(state="disabled")
            self._status.configure(text="Transcribing…")

    def _record_thread(self):
        sep = MODELS[self._lang]["sep"]
        rec = vosk.KaldiRecognizer(self._model, SAMPLE_RATE)
        accumulated = ""

        with sd.RawInputStream(samplerate=SAMPLE_RATE, blocksize=4096, dtype="int16", channels=1) as stream:
            while self._recording:
                data, _ = stream.read(4096)
                if rec.AcceptWaveform(bytes(data)):
                    word = json.loads(rec.Result()).get("text", "")
                    if word:
                        accumulated += word + sep
                        self.after(0, lambda t=accumulated: self._set_text(t))
                else:
                    partial = json.loads(rec.PartialResult()).get("partial", "")
                    self.after(0, lambda t=accumulated + partial: self._set_text(t))

        tail = json.loads(rec.FinalResult()).get("text", "")
        if tail:
            accumulated += tail + sep

        text = accumulated.strip()
        self.after(0, lambda: self._finish(text))

    def _finish(self, text: str):
        self._btn.configure(
            text="● Start Recording", fg_color="#2d7a2d", hover_color="#3a9a3a", state="normal"
        )
        if text:
            self._set_text(text)
            self._status.configure(text="Injecting…")
            self.after(150, lambda: self._send(text))
        else:
            self._status.configure(text="(nothing heard)")

    def _send(self, text: str):
        suffix = " " if self._lang == "EN" else ""
        _inject_text(text + suffix)
        self._status.configure(text="Ready")

    # ── UI helpers ─────────────────────────────────────────────────────────────

    def _set_text(self, text: str):
        self._textbox.configure(state="normal")
        self._textbox.delete("1.0", "end")
        if text:
            self._textbox.insert("1.0", text)
        self._textbox.configure(state="disabled")


def main():
    app = TypeLessApp()
    app.mainloop()


if __name__ == "__main__":
    main()
