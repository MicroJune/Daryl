"""Lightweight audio feedback for recording state changes.

Uses winsound.Beep which on Windows 10+ routes through the audio driver
(no PC-speaker dependency).  Each call is dispatched to a daemon thread
so the UI is never blocked.
"""

from __future__ import annotations

import logging
import threading
import winsound

LOGGER = logging.getLogger(__name__)

# (frequency_hz, duration_ms)
_START: tuple[int, int] = (1000, 60)   # crisp high note  → "recording started"
_STOP:  tuple[int, int] = (700,  80)   # softer lower note → "recording stopped"


def _play(freq: int, ms: int) -> None:
    try:
        winsound.Beep(freq, ms)
    except Exception:
        LOGGER.debug("winsound.Beep failed", exc_info=True)


def play_start() -> None:
    """Play the 'recording started' cue (non-blocking)."""
    threading.Thread(target=_play, args=_START, daemon=True, name="beep-start").start()


def play_stop() -> None:
    """Play the 'recording stopped' cue (non-blocking)."""
    threading.Thread(target=_play, args=_STOP, daemon=True, name="beep-stop").start()
