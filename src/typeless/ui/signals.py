"""Cross-thread signal bus — backend threads emit, UI slots consume.

All signals here are safe to emit from any thread. Qt automatically queues
delivery to the main thread when the receiver lives there.
"""
from __future__ import annotations

from PyQt6.QtCore import QObject, pyqtSignal


class AppSignals(QObject):
    """Hub for all async events that cross the thread boundary."""

    # ASR engine lifecycle
    engine_loaded = pyqtSignal()
    engine_preload_error = pyqtSignal(str)
    engine_error = pyqtSignal(str)

    # Audio / transcription
    transcription_done = pyqtSignal(str)
    transcription_error = pyqtSignal(str)
    recording_error = pyqtSignal(object)   # Exception

    # Hotkey subsystem
    hotkey_triggered = pyqtSignal()
    hotkey_captured = pyqtSignal(object)   # str | None
    hotkey_blocked = pyqtSignal()

    # Post-transcription processing pipeline
    pipeline_step = pyqtSignal(str, object)  # (text, remaining_steps: list)
    pipeline_error = pyqtSignal(str, str)    # (error_msg, step_name)

    # Meeting translation mode
    meeting_loaded = pyqtSignal()
    meeting_load_error = pyqtSignal(str)

    # Generic status warning from background threads (resets record UI, shows msg)
    status_warning = pyqtSignal(str)
