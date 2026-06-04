"""Windows-specific window and text injection helpers."""

from __future__ import annotations

import ctypes
from dataclasses import dataclass
import sys

GWL_EXSTYLE = -20
WS_EX_NOACTIVATE = 0x08000000
KEYEVENTF_UNICODE = 0x0004
KEYEVENTF_KEYUP = 0x0002


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", ctypes.c_ushort),
        ("wScan", ctypes.c_ushort),
        ("dwFlags", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
    ]


class INPUT(ctypes.Structure):
    class U(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT)]

    _anonymous_ = ("_u",)
    _fields_ = [("type", ctypes.c_ulong), ("_u", U)]


@dataclass(frozen=True)
class TextInjectionTarget:
    """The external window that should receive transcribed text."""

    hwnd: int

    @property
    def has_window(self) -> bool:
        return self.hwnd != 0

    def restore(self) -> None:
        if self.hwnd:
            restore_foreground(self.hwnd)

    def inject(self, text: str) -> None:
        inject_text(text)


def ensure_windows() -> None:
    if sys.platform != "win32":
        sys.exit("[ERROR] TypeLess only runs on Windows.")


def capture_text_target() -> TextInjectionTarget:
    return TextInjectionTarget(hwnd=get_foreground_window())


def get_foreground_window() -> int:
    return ctypes.windll.user32.GetForegroundWindow()


def inject_text(text: str) -> None:
    utf16 = text.encode("utf-16-le")
    code_units = [
        int.from_bytes(utf16[i : i + 2], "little") for i in range(0, len(utf16), 2)
    ]
    events: list[INPUT] = []
    for code in code_units:
        for flags in (KEYEVENTF_UNICODE, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP):
            inp = INPUT()
            inp.type = 1
            inp.ki.wVk = 0
            inp.ki.wScan = code
            inp.ki.dwFlags = flags
            inp.ki.time = 0
            inp.ki.dwExtraInfo = ctypes.pointer(ctypes.c_ulong(0))
            events.append(inp)
    arr = (INPUT * len(events))(*events)
    ctypes.windll.user32.SendInput(len(events), arr, ctypes.sizeof(INPUT))


def restore_foreground(hwnd: int) -> None:
    ctypes.windll.user32.AllowSetForegroundWindow(0xFFFFFFFF)
    ctypes.windll.user32.SetForegroundWindow(hwnd)


def set_no_activate(hwnd: int) -> None:
    style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE)
