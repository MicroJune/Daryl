"""Global keyboard and mouse hotkey management."""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
from collections.abc import Callable
import logging
import threading
from typing import Any

import keyboard
import mouse as mouse_lib

LOGGER = logging.getLogger(__name__)

MOUSE_PREFIX = "mouse:"

MOUSE_LABELS: dict[str, str] = {
    "mouse:left": "Mouse Left",
    "mouse:right": "Mouse Right",
    "mouse:middle": "Mouse Middle",
    "mouse:x": "Mouse X1",
    "mouse:x2": "Mouse X2",
}

_MODIFIERS = frozenset({"ctrl", "alt", "shift", "windows"})

# Normalize raw event key names (keyboard library may return "left ctrl" etc.)
_CANONICAL: dict[str, str] = {
    "left ctrl": "ctrl",   "right ctrl": "ctrl",
    "left alt": "alt",     "right alt": "alt",
    "left shift": "shift", "right shift": "shift",
    "left windows": "windows", "right windows": "windows",
    "win": "windows", "left win": "windows", "right win": "windows",
    "esc": "escape",
}

_FUNCTION_KEYS = frozenset(f"f{i}" for i in range(1, 13))

_BLOCKED_NORMALIZED: frozenset[str] = frozenset(
    "+".join(sorted(h.lower().split("+")))
    for h in [
        "alt+f4",
        "alt+tab",
        "alt+shift+tab",
        "ctrl+esc",
        "ctrl+escape",
        "ctrl+alt+del",
        "ctrl+alt+delete",
        "ctrl+shift+esc",
        "ctrl+shift+escape",
    ]
)

# ── Win32 RegisterHotKey constants ────────────────────────────────────────────
_WM_HOTKEY = 0x0312
_WM_QUIT = 0x0012
_MOD_ALT = 0x0001
_MOD_CONTROL = 0x0002
_MOD_SHIFT = 0x0004
_MOD_WIN = 0x0008
_MOD_NOREPEAT = 0x4000  # suppress auto-repeat WM_HOTKEY floods

_user32 = ctypes.windll.user32
_kernel32 = ctypes.windll.kernel32

_WIN32_MOD_MAP: dict[str, int] = {
    "ctrl": _MOD_CONTROL,
    "alt": _MOD_ALT,
    "shift": _MOD_SHIFT,
    "windows": _MOD_WIN,
}

_VK_MAP: dict[str, int] = {
    "space": 0x20,
    "enter": 0x0D, "return": 0x0D,
    "tab": 0x09,
    "backspace": 0x08,
    "escape": 0x1B, "esc": 0x1B,
    "delete": 0x2E, "del": 0x2E,
    "insert": 0x2D, "ins": 0x2D,
    "home": 0x24,
    "end": 0x23,
    "page up": 0x21, "pageup": 0x21,
    "page down": 0x22, "pagedown": 0x22,
    "left": 0x25, "right": 0x27, "up": 0x26, "down": 0x28,
    "f1": 0x70, "f2": 0x71, "f3": 0x72, "f4": 0x73,
    "f5": 0x74, "f6": 0x75, "f7": 0x76, "f8": 0x77,
    "f9": 0x78, "f10": 0x79, "f11": 0x7A, "f12": 0x7B,
    "`": 0xC0, "grave": 0xC0,
    "-": 0xBD, "minus": 0xBD,
    "=": 0xBB, "equal": 0xBB,
    "[": 0xDB, "]": 0xDD,
    "\\": 0xDC, ";": 0xBA,
    "'": 0xDE, ",": 0xBC, ".": 0xBE, "/": 0xBF,
}

_HOTKEY_ID = 0x4C53  # "LS" — arbitrary; only one hotkey registered at a time


def _parse_hotkey(hotkey: str) -> tuple[int, int] | None:
    """Parse 'ctrl+shift+space' into (win32_modifiers, vk_code), or None."""
    parts = [p.strip().lower() for p in hotkey.split("+")]
    modifiers = 0
    vk: int | None = None
    for part in parts:
        if part in _WIN32_MOD_MAP:
            modifiers |= _WIN32_MOD_MAP[part]
        elif part in _VK_MAP:
            vk = _VK_MAP[part]
        elif len(part) == 1 and part.isalpha():
            vk = ord(part.upper())
        elif len(part) == 1 and part.isdigit():
            vk = ord(part)
        else:
            LOGGER.warning("Unknown key %r in hotkey %r", part, hotkey)
            return None
    if vk is None:
        LOGGER.warning("No trigger key found in hotkey %r", hotkey)
        return None
    return modifiers, vk


def _canonical_name(name: str) -> str:
    return _CANONICAL.get(name, name)


def _is_blocked_hotkey(hotkey: str) -> bool:
    parts = set(hotkey.lower().split("+"))
    if "windows" in parts:
        return True
    has_modifier = bool(parts & _MODIFIERS)
    non_mod = parts - _MODIFIERS
    is_bare_fn = (
        not has_modifier
        and len(non_mod) == 1
        and next(iter(non_mod)) in _FUNCTION_KEYS
    )
    if not has_modifier and not is_bare_fn:
        return True
    return "+".join(sorted(parts)) in _BLOCKED_NORMALIZED


def format_hotkey(hotkey: str) -> str:
    return MOUSE_LABELS.get(hotkey, hotkey)


class HotkeyManager:
    """Manages one global keyboard combo or mouse-button hotkey."""

    def __init__(self, on_trigger: Callable[[], None]) -> None:
        self._on_trigger = on_trigger
        self._current = ""
        self._mouse_hook: Any = None
        self._hotkey_thread: threading.Thread | None = None
        self._hotkey_thread_id: int | None = None

    @property
    def current(self) -> str:
        return self._current

    def register(self, hotkey: str) -> None:
        self.unregister()
        self._current = hotkey
        LOGGER.info("Registering hotkey %r", hotkey)
        if hotkey.startswith(MOUSE_PREFIX):
            self._register_mouse(hotkey[len(MOUSE_PREFIX):])
        elif hotkey:
            parsed = _parse_hotkey(hotkey)
            if parsed is not None:
                self._register_win32(*parsed)
            else:
                LOGGER.error("Could not register hotkey %r: unmappable key", hotkey)

    def _register_win32(self, modifiers: int, vk: int) -> None:
        ready = threading.Event()
        thread_id_holder: list[int] = []

        def run() -> None:
            tid = _kernel32.GetCurrentThreadId()
            thread_id_holder.append(tid)

            if not _user32.RegisterHotKey(None, _HOTKEY_ID, modifiers | _MOD_NOREPEAT, vk):
                LOGGER.error("RegisterHotKey failed: error %d", _kernel32.GetLastError())
                ready.set()
                return
            LOGGER.info("Win32 hotkey registered: modifiers=0x%x vk=0x%x", modifiers, vk)

            ready.set()

            msg = wintypes.MSG()
            while _user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
                if msg.message == _WM_HOTKEY and msg.wParam == _HOTKEY_ID:
                    self._on_trigger()

            _user32.UnregisterHotKey(None, _HOTKEY_ID)

        self._hotkey_thread = threading.Thread(target=run, daemon=True, name="hotkey-loop")
        self._hotkey_thread.start()
        ready.wait(timeout=2.0)
        self._hotkey_thread_id = thread_id_holder[0] if thread_id_holder else None

    def unregister(self) -> None:
        if not self._current:
            return
        prev, self._current = self._current, ""
        if prev.startswith(MOUSE_PREFIX):
            if self._mouse_hook is not None:
                try:
                    mouse_lib.unhook(self._mouse_hook)
                except Exception:
                    LOGGER.warning("Failed to unhook mouse button %r", prev)
                self._mouse_hook = None
        else:
            tid = self._hotkey_thread_id
            self._hotkey_thread_id = None
            self._hotkey_thread = None
            if tid is not None:
                _user32.PostThreadMessageW(tid, _WM_QUIT, 0, 0)

    def capture_async(
        self,
        on_captured: Callable[[str | None], None],
        on_blocked: Callable[[], None] | None = None,
    ) -> None:
        done = threading.Event()

        def finish(value: str | None) -> None:
            if not done.is_set():
                done.set()
                on_captured(value)

        def capture_keyboard() -> None:
            pressed: set[str] = set()

            def on_key(event: Any) -> bool | None:
                if done.is_set():
                    return False

                name = _canonical_name((event.name or "").lower())
                if not name:
                    return True  # suppress unknown key

                if event.event_type == keyboard.KEY_DOWN:
                    pressed.add(name)
                    return True  # suppress while building combo

                if event.event_type == keyboard.KEY_UP:
                    if name in _MODIFIERS:
                        pressed.discard(name)
                        return True  # suppress modifier release

                    if name == "escape":
                        finish(None)
                        return True

                    combo = frozenset(pressed) - {"escape"}
                    pressed.discard(name)
                    mods = sorted(k for k in combo if k in _MODIFIERS)
                    hotkey = "+".join(mods + [name])

                    if _is_blocked_hotkey(hotkey):
                        if on_blocked:
                            on_blocked()
                        pressed.intersection_update(_MODIFIERS)
                        return True

                    finish(hotkey)
                    return True

                return True  # suppress all other event types

            hook = keyboard.hook(on_key, suppress=True)
            done.wait()
            try:
                keyboard.unhook(hook)
            except Exception:
                LOGGER.warning("Failed to unhook keyboard capture hook")

        def capture_mouse() -> None:
            def on_event(event: Any) -> None:
                if (
                    isinstance(event, mouse_lib.ButtonEvent)
                    and event.event_type == mouse_lib.DOWN
                    and event.button not in ("left", "right")
                ):
                    finish(f"{MOUSE_PREFIX}{event.button}")
            hook = mouse_lib.hook(on_event)
            done.wait()
            try:
                mouse_lib.unhook(hook)
            except Exception:
                pass

        threading.Thread(target=capture_keyboard, daemon=True).start()
        threading.Thread(target=capture_mouse, daemon=True).start()

    def _register_mouse(self, button: str) -> None:
        def on_event(event: Any) -> None:
            if (
                isinstance(event, mouse_lib.ButtonEvent)
                and event.event_type == mouse_lib.DOWN
                and event.button == button
            ):
                self._on_trigger()

        self._mouse_hook = on_event
        mouse_lib.hook(on_event)
