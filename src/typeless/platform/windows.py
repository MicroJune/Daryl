"""Windows-specific window and text injection helpers."""

from __future__ import annotations

import ctypes
from dataclasses import dataclass
import sys

if sys.platform == "win32":
    USER32 = ctypes.windll.user32
    KERNEL32 = ctypes.windll.kernel32

    USER32.GetForegroundWindow.restype = ctypes.c_void_p
    USER32.GetGUIThreadInfo.argtypes = (ctypes.c_ulong, ctypes.c_void_p)
    USER32.GetGUIThreadInfo.restype = ctypes.c_bool
    USER32.GetWindowThreadProcessId.argtypes = (ctypes.c_void_p, ctypes.c_void_p)
    USER32.GetWindowThreadProcessId.restype = ctypes.c_ulong
    USER32.IsWindow.argtypes = (ctypes.c_void_p,)
    USER32.IsWindow.restype = ctypes.c_bool
    USER32.IsIconic.argtypes = (ctypes.c_void_p,)
    USER32.IsIconic.restype = ctypes.c_bool
    USER32.ShowWindow.argtypes = (ctypes.c_void_p, ctypes.c_int)
    USER32.SetForegroundWindow.argtypes = (ctypes.c_void_p,)
    USER32.SetForegroundWindow.restype = ctypes.c_bool
    USER32.BringWindowToTop.argtypes = (ctypes.c_void_p,)
    USER32.SetFocus.argtypes = (ctypes.c_void_p,)
    USER32.AttachThreadInput.argtypes = (ctypes.c_ulong, ctypes.c_ulong, ctypes.c_bool)
    USER32.AttachThreadInput.restype = ctypes.c_bool
    USER32.GetWindowLongW.argtypes = (ctypes.c_void_p, ctypes.c_int)
    USER32.SetWindowLongW.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_long)
    USER32.SetLayeredWindowAttributes.argtypes = (ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ubyte, ctypes.c_ulong)
    USER32.SetLayeredWindowAttributes.restype = ctypes.c_bool
    KERNEL32.GetCurrentThreadId.restype = ctypes.c_ulong
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID.argtypes = (ctypes.c_wchar_p,)
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID.restype = ctypes.c_long
else:
    USER32 = None
    KERNEL32 = None

GWL_EXSTYLE = -20
WS_EX_NOACTIVATE = 0x08000000
WS_EX_APPWINDOW = 0x00040000
WS_EX_LAYERED = 0x00080000
LWA_ALPHA = 0x00000002
KEYEVENTF_UNICODE = 0x0004
KEYEVENTF_KEYUP = 0x0002
SW_RESTORE = 9
WM_CHAR = 0x0102


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", ctypes.c_ushort),
        ("wScan", ctypes.c_ushort),
        ("dwFlags", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("dwExtraInfo", ctypes.c_void_p),
    ]


class INPUT(ctypes.Structure):
    class U(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT)]

    _anonymous_ = ("_u",)
    _fields_ = [("type", ctypes.c_ulong), ("_u", U)]


if sys.platform == "win32":
    USER32.SendInput.argtypes = (ctypes.c_uint, ctypes.POINTER(INPUT), ctypes.c_int)
    USER32.SendInput.restype = ctypes.c_uint
    USER32.PostMessageW.argtypes = (ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint, ctypes.c_int)
    USER32.PostMessageW.restype = ctypes.c_bool


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


class GUITHREADINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_ulong),
        ("flags", ctypes.c_ulong),
        ("hwndActive", ctypes.c_void_p),
        ("hwndFocus", ctypes.c_void_p),
        ("hwndCapture", ctypes.c_void_p),
        ("hwndMenuOwner", ctypes.c_void_p),
        ("hwndMoveSize", ctypes.c_void_p),
        ("hwndCaret", ctypes.c_void_p),
        ("rcCaret", RECT),
    ]


class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


@dataclass(frozen=True)
class TextInjectionTarget:
    """The external window/control that should receive transcribed text."""

    foreground_hwnd: int = 0
    focus_hwnd: int = 0

    @property
    def has_window(self) -> bool:
        return self.foreground_hwnd != 0

    def restore(self) -> None:
        if self.foreground_hwnd:
            restore_foreground(self.foreground_hwnd, self.focus_hwnd)

    def inject(self, text: str) -> None:
        if self.focus_hwnd and post_text(self.focus_hwnd, text):
            return
        inject_text(text)


def ensure_windows() -> None:
    if sys.platform != "win32":
        sys.exit("[ERROR] TypeLess only runs on Windows.")


def set_app_user_model_id(app_id: str = "Daryl.TypeLess") -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
    except Exception:
        pass


def capture_text_target() -> TextInjectionTarget:
    foreground_hwnd = get_foreground_window()
    return TextInjectionTarget(
        foreground_hwnd=foreground_hwnd,
        focus_hwnd=get_focused_control(foreground_hwnd),
    )


def available_physical_memory_mb() -> int:
    status = MEMORYSTATUSEX()
    status.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    if not KERNEL32.GlobalMemoryStatusEx(ctypes.byref(status)):
        return 0
    return int(status.ullAvailPhys // (1024 * 1024))


def get_foreground_window() -> int:
    return _hwnd_to_int(USER32.GetForegroundWindow())


def get_focused_control(foreground_hwnd: int) -> int:
    if not foreground_hwnd:
        return 0

    thread_id = USER32.GetWindowThreadProcessId(_as_hwnd(foreground_hwnd), None)
    info = GUITHREADINFO()
    info.cbSize = ctypes.sizeof(GUITHREADINFO)
    if not USER32.GetGUIThreadInfo(thread_id, ctypes.byref(info)):
        return 0

    return _hwnd_to_int(info.hwndFocus) or _hwnd_to_int(info.hwndCaret)


def post_text(hwnd: int, text: str) -> bool:
    """Send text directly to hwnd via WM_CHAR, no focus required."""
    if not hwnd or not USER32.IsWindow(_as_hwnd(hwnd)):
        return False
    utf16 = text.encode("utf-16-le")
    code_units = [
        int.from_bytes(utf16[i : i + 2], "little") for i in range(0, len(utf16), 2)
    ]
    for code in code_units:
        USER32.PostMessageW(_as_hwnd(hwnd), WM_CHAR, code, 1)
    return True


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
            inp.ki.dwExtraInfo = None
            events.append(inp)
    arr = (INPUT * len(events))(*events)
    USER32.SendInput(len(events), arr, ctypes.sizeof(INPUT))


def restore_foreground(hwnd: int, focus_hwnd: int = 0) -> None:
    if not hwnd or not USER32.IsWindow(_as_hwnd(hwnd)):
        return

    current_thread_id = KERNEL32.GetCurrentThreadId()
    target_thread_id = USER32.GetWindowThreadProcessId(_as_hwnd(hwnd), None)
    foreground_thread_id = 0
    current_foreground_hwnd = get_foreground_window()
    if current_foreground_hwnd:
        foreground_thread_id = USER32.GetWindowThreadProcessId(
            _as_hwnd(current_foreground_hwnd),
            None,
        )

    attached_thread_ids = _attach_input_threads(
        current_thread_id,
        {target_thread_id, foreground_thread_id},
    )

    try:
        USER32.AllowSetForegroundWindow(0xFFFFFFFF)
        if USER32.IsIconic(_as_hwnd(hwnd)):
            USER32.ShowWindow(_as_hwnd(hwnd), SW_RESTORE)
        USER32.SetForegroundWindow(_as_hwnd(hwnd))
        USER32.BringWindowToTop(_as_hwnd(hwnd))
        if focus_hwnd and USER32.IsWindow(_as_hwnd(focus_hwnd)):
            USER32.SetFocus(_as_hwnd(focus_hwnd))
    finally:
        _detach_input_threads(current_thread_id, attached_thread_ids)


def _attach_input_threads(current_thread_id: int, thread_ids: set[int]) -> set[int]:
    attached: set[int] = set()
    for thread_id in thread_ids:
        if thread_id and thread_id != current_thread_id:
            if USER32.AttachThreadInput(
                current_thread_id,
                thread_id,
                True,
            ):
                attached.add(thread_id)
    return attached


def _detach_input_threads(current_thread_id: int, thread_ids: set[int]) -> None:
    for thread_id in thread_ids:
        USER32.AttachThreadInput(current_thread_id, thread_id, False)


def _hwnd_to_int(hwnd: object) -> int:
    value = getattr(hwnd, "value", hwnd)
    if value is None:
        return 0
    return int(value)


def _as_hwnd(hwnd: int) -> ctypes.c_void_p:
    return ctypes.c_void_p(hwnd)


def set_no_activate(hwnd: int, *, show_in_taskbar: bool = False) -> None:
    hwnd_pointer = _as_hwnd(hwnd)
    style = USER32.GetWindowLongW(hwnd_pointer, GWL_EXSTYLE)
    style |= WS_EX_NOACTIVATE
    if show_in_taskbar:
        style |= WS_EX_APPWINDOW
    USER32.SetWindowLongW(hwnd_pointer, GWL_EXSTYLE, style)


def clear_no_activate(hwnd: int) -> None:
    hwnd_pointer = _as_hwnd(hwnd)
    style = USER32.GetWindowLongW(hwnd_pointer, GWL_EXSTYLE)
    USER32.SetWindowLongW(hwnd_pointer, GWL_EXSTYLE, style & ~WS_EX_NOACTIVATE)


def apply_dark_titlebar(hwnd: int) -> None:
    """Force dark title bar on Windows 10 1809+ / Windows 11."""
    if sys.platform != "win32":
        return
    try:
        DWMWA_USE_IMMERSIVE_DARK_MODE = 20
        value = ctypes.c_int(1)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            _as_hwnd(hwnd),
            DWMWA_USE_IMMERSIVE_DARK_MODE,
            ctypes.byref(value),
            ctypes.sizeof(value),
        )
    except Exception:
        pass


def set_layered_alpha(hwnd: int, alpha: int) -> None:
    """Add WS_EX_LAYERED and set window alpha (0=invisible, 255=opaque)."""
    if sys.platform != "win32":
        return
    hwnd_p = _as_hwnd(hwnd)
    style = USER32.GetWindowLongW(hwnd_p, GWL_EXSTYLE)
    USER32.SetWindowLongW(hwnd_p, GWL_EXSTYLE, style | WS_EX_LAYERED)
    USER32.SetLayeredWindowAttributes(hwnd_p, 0, alpha, LWA_ALPHA)


def clear_layered(hwnd: int) -> None:
    """Remove WS_EX_LAYERED, restoring normal DWM compositing."""
    if sys.platform != "win32":
        return
    hwnd_p = _as_hwnd(hwnd)
    style = USER32.GetWindowLongW(hwnd_p, GWL_EXSTYLE)
    USER32.SetWindowLongW(hwnd_p, GWL_EXSTYLE, style & ~WS_EX_LAYERED)
