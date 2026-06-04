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

    def capture_async(self, on_captured: Callable[[str], None]) -> None:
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
                if (
                    isinstance(event, mouse_lib.ButtonEvent)
                    and event.event_type == mouse_lib.DOWN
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
