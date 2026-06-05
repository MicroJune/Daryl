"""Global keyboard and mouse hotkey management."""

from __future__ import annotations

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
        prev, self._current = self._current, ""
        if prev.startswith(MOUSE_PREFIX):
            if self._mouse_hook is not None:
                try:
                    mouse_lib.unhook(self._mouse_hook)
                except Exception:
                    LOGGER.warning("Failed to unhook mouse button %r", prev)
                self._mouse_hook = None
        else:
            try:
                keyboard.remove_hotkey(prev)
            except Exception:
                LOGGER.warning("Failed to remove keyboard hotkey %r — hook may linger", prev)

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
                # Once done, let all events pass through until the hook is removed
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

                    # Non-modifier released: ESC cancels capture
                    if name == "escape":
                        finish(None)
                        return True

                    # Build hotkey string: sorted modifiers + trigger key
                    combo = frozenset(pressed) - {"escape"}
                    pressed.discard(name)
                    mods = sorted(k for k in combo if k in _MODIFIERS)
                    hotkey = "+".join(mods + [name])

                    if _is_blocked_hotkey(hotkey):
                        if on_blocked:
                            on_blocked()
                        pressed.intersection_update(_MODIFIERS)  # keep held modifiers, drop trigger key
                        return True  # keep listening (same hook, no loop)

                    finish(hotkey)
                    return True

                return True  # suppress all other event types

            hook = keyboard.hook(on_key, suppress=True)
            done.wait()  # blocks until finish() or mouse capture sets done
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
