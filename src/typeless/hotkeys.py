"""Global keyboard and mouse hotkey management."""

from __future__ import annotations

from collections.abc import Callable
import threading
from typing import Any

import keyboard
import mouse as mouse_lib

MOUSE_PREFIX = "mouse:"

MOUSE_LABELS: dict[str, str] = {
    "mouse:left": "Mouse Left",
    "mouse:right": "Mouse Right",
    "mouse:middle": "Mouse Middle",
    "mouse:x": "Mouse X1",
    "mouse:x2": "Mouse X2",
}

_MODIFIERS = frozenset({"ctrl", "alt", "shift", "windows", "win"})
_FUNCTION_KEYS = frozenset(f"f{i}" for i in range(1, 13))

# Normalized (sorted parts, lowercased) system shortcuts to block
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


def _is_blocked_hotkey(hotkey: str) -> bool:
    parts = set(hotkey.lower().split("+"))
    # Block all Windows-key combinations
    if parts & {"windows", "win"}:
        return True
    has_modifier = bool(parts & _MODIFIERS)
    non_mod = parts - _MODIFIERS
    # Allow bare function keys (F1–F12) without a modifier
    is_bare_fn = (
        not has_modifier
        and len(non_mod) == 1
        and next(iter(non_mod)) in _FUNCTION_KEYS
    )
    # Reject single letters / symbols with no modifier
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

    @property
    def current(self) -> str:
        return self._current

    def register(self, hotkey: str) -> None:
        self.unregister()
        self._current = hotkey
        if hotkey.startswith(MOUSE_PREFIX):
            self._register_mouse(hotkey[len(MOUSE_PREFIX):])
        elif hotkey:
            keyboard.add_hotkey(hotkey, self._on_trigger, suppress=True)

    def unregister(self) -> None:
        if not self._current:
            return
        if self._current.startswith(MOUSE_PREFIX):
            if self._mouse_hook is not None:
                try:
                    mouse_lib.unhook(self._mouse_hook)
                except Exception:
                    pass
                self._mouse_hook = None
        else:
            try:
                keyboard.remove_hotkey(self._current)
            except Exception:
                pass
        self._current = ""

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
            while not done.is_set():
                hotkey = keyboard.read_hotkey(suppress=True)
                if done.is_set():
                    return
                # Strip any residual ESC that leaked into the combo
                parts = [p for p in hotkey.lower().split("+") if p not in ("escape", "esc")]
                if not parts:
                    finish(None)
                    return
                clean = "+".join(parts)
                # Pure ESC press (before stripping left nothing meaningful)
                if clean in ("escape", "esc"):
                    finish(None)
                    return
                if _is_blocked_hotkey(clean):
                    if on_blocked:
                        on_blocked()
                    continue
                finish(clean)
                return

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
