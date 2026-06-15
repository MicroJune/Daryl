"""TypeLess main application window — PyQt6 controller.

Architecture
------------
TypeLessApp (QMainWindow)
  ├─ MainView          – expanded UI widget (pure UI, no logic)
  ├─ CompactBar        – frameless pill window (pure UI, no logic)
  ├─ SettingsDialog    – modal settings panel (opened on demand)
  └─ AppSignals        – cross-thread signal bus (backend → main thread)

Adding a new post-transcription pipeline step
---------------------------------------------
1. Create a processor class with ``process_async(text, on_result, on_error)``.
2. Add a config flag and (optionally) a toggle in MainView.
3. Append ``(status_label, processor_instance)`` to the pipeline list in
   ``_on_transcribed``.  Nothing else needs to change.
"""
from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from typing import Any

from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication, QMainWindow

from typeless.asr.engine import SenseVoiceEngine
from typeless.audio.recorder import AudioRecorder
from typeless.config import Config
from typeless.format import apply as format_apply
from typeless.hotkeys import HotkeyManager
from typeless.paths import bundle_root
from typeless.platform.windows import (
    TextInjectionTarget,
    apply_dark_titlebar,
    capture_text_target,
    clear_layered,
    set_layered_alpha,
    set_no_activate,
)
from typeless.polish import Polisher
from typeless.sound import play_start, play_stop
from typeless.translation import Translator
from typeless.meeting.pipeline import MeetingPipeline
from typeless.ui.dialogs.settings_dialog import SettingsDialog
from typeless.ui.signals import AppSignals
from typeless.ui.views.compact_bar import CompactBar
from typeless.ui.views.main_view import MainView
from typeless.ui.views.subtitle_bar import SubtitleBar

LOGGER = logging.getLogger(__name__)

_WIN_W, _WIN_H = 300, 340


class TypeLessApp(QMainWindow):
    def __init__(self, engine=None) -> None:
        super().__init__(None, Qt.WindowType.WindowStaysOnTopHint)

        self._config = Config.load()
        self._engine = engine if engine is not None else SenseVoiceEngine()
        self._recorder = AudioRecorder(sample_rate=self._engine.SAMPLE_RATE)
        self._hotkeys = HotkeyManager(on_trigger=self._on_hotkey_trigger)
        self._text_target = TextInjectionTarget()
        self._signals = AppSignals()

        self._engine_loading = False
        self._start_on_ready = False
        self._processing = False  # True while transcribing/pipeline running
        self._settings_dialog: SettingsDialog | None = None

        self._meeting_active = False
        self._meeting_loading = False
        self._meeting_pipeline: MeetingPipeline | None = None
        self._subtitle_bar: SubtitleBar | None = None

        self._build_ui()
        self._wire_ui_signals()
        self._wire_backend_signals()

        self._set_window_icon()
        QTimer.singleShot(0, self._on_startup)

    # ── Construction ──────────────────────────────────────────────── #

    def _build_ui(self) -> None:
        self.setWindowTitle("TypeLess")
        self.setFixedSize(_WIN_W, _WIN_H)

        self._main_view = MainView(
            self,
            polish=self._config.polish,
            translate=self._config.translate,
        )
        self.setCentralWidget(self._main_view)

        # Compact bar lives as a separate top-level frameless window
        self._compact_bar = CompactBar()

    def _wire_ui_signals(self) -> None:
        """Connect pure UI signals → controller methods."""
        mv = self._main_view
        mv.record_clicked.connect(self._toggle_recording)
        mv.settings_clicked.connect(self._show_settings)
        mv.compact_clicked.connect(self._enter_compact_mode)
        mv.polish_toggled.connect(self._on_polish_toggle)
        mv.translate_toggled.connect(self._on_translate_toggle)
        mv.meeting_toggled.connect(self._on_meeting_toggle)

        cb = self._compact_bar
        cb.record_clicked.connect(self._toggle_recording)
        cb.expand_clicked.connect(self._exit_compact_mode)
        cb.close_clicked.connect(self.close)
        cb.meeting_clicked.connect(self._toggle_meeting_compact)

    def _wire_backend_signals(self) -> None:
        """Connect AppSignals (cross-thread) → main-thread UI handlers."""
        s = self._signals
        s.engine_loaded.connect(self._on_engine_loaded)
        s.engine_preload_error.connect(self._on_engine_preload_error)
        s.engine_error.connect(self._on_engine_error)
        s.transcription_done.connect(self._on_transcribed)
        s.transcription_error.connect(self._on_transcription_error)
        s.recording_error.connect(self._on_recording_error)
        s.hotkey_triggered.connect(self._toggle_recording)
        s.hotkey_captured.connect(self._finish_hotkey_capture)
        s.hotkey_blocked.connect(
            lambda: self._set_status("Reserved by system — try another")
        )
        s.pipeline_step.connect(self._run_pipeline)
        s.pipeline_error.connect(self._on_pipeline_error)
        s.meeting_loaded.connect(self._on_meeting_loaded)
        s.meeting_load_error.connect(self._on_meeting_load_error)
        s.status_warning.connect(self._on_status_warning)

    def _set_window_icon(self) -> None:
        try:
            ico = bundle_root() / "src" / "img" / "typeless.ico"
            if ico.exists():
                self.setWindowIcon(QIcon(str(ico)))
        except Exception:
            LOGGER.debug("Failed to set window icon", exc_info=True)

    # ── HWND helpers (Windows-specific) ───────────────────────────── #

    def _hwnd(self) -> int:
        try:
            return int(self.winId())
        except Exception:
            return 0

    def _own_hwnds(self) -> set[int]:
        hwnds = {self._hwnd()}
        if self._compact_bar.isVisible():
            try:
                hwnds.add(int(self._compact_bar.winId()))
            except Exception:
                pass
        return {h for h in hwnds if h}

    def _apply_no_activate(self) -> None:
        hwnd = self._hwnd()
        if hwnd:
            set_no_activate(hwnd, show_in_taskbar=True)
        if self._compact_bar.isVisible():
            try:
                compact_hwnd = int(self._compact_bar.winId())
            except Exception:
                compact_hwnd = 0
            if compact_hwnd:
                set_no_activate(compact_hwnd)

    # ── Qt events ─────────────────────────────────────────────────── #

    def showEvent(self, event) -> None:
        super().showEvent(event)
        hwnd = self._hwnd()
        if hwnd:
            apply_dark_titlebar(hwnd)
        QTimer.singleShot(200, self._apply_no_activate)

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        from PyQt6.QtCore import QEvent
        if event.type() == QEvent.Type.WindowStateChange and not self.isMinimized():
            QTimer.singleShot(50, self._apply_no_activate)

    def closeEvent(self, event) -> None:
        self._recorder.stop()
        self._hotkeys.unregister()
        if self._meeting_pipeline is not None:
            self._meeting_pipeline.stop()
        if self._subtitle_bar is not None:
            self._subtitle_bar.close()
        self._compact_bar.close()
        super().closeEvent(event)
        QApplication.quit()

    # ── Compact mode ─────────────────────────────────────────────── #

    def _enter_compact_mode(self) -> None:
        pos = self.pos()
        self.hide()
        self._compact_bar.move(pos)
        self._compact_bar.show()
        QTimer.singleShot(100, self._apply_compact_no_activate)

    def _apply_compact_no_activate(self) -> None:
        try:
            hwnd = int(self._compact_bar.winId())
            if hwnd:
                set_no_activate(hwnd)
        except Exception:
            pass

    def _exit_compact_mode(self) -> None:
        pos = self._compact_bar.pos()
        self._compact_bar.hide()

        # Flash-free reveal: go invisible at the DWM level while Qt repaints
        hwnd = self._hwnd()
        if hwnd:
            set_layered_alpha(hwnd, 0)
            apply_dark_titlebar(hwnd)
        self.move(pos)
        self.show()
        self.repaint()
        if hwnd:
            clear_layered(hwnd)
        QTimer.singleShot(200, self._apply_no_activate)

    # ── Settings dialog ───────────────────────────────────────────── #

    def _show_settings(self) -> None:
        if self._settings_dialog is not None and self._settings_dialog.isVisible():
            self._settings_dialog.raise_()
            self._settings_dialog.activateWindow()
            return

        dlg = SettingsDialog(self._config, self)
        self._settings_dialog = dlg

        dlg.hotkey_change_requested.connect(
            lambda: self._start_hotkey_capture(
                on_done=lambda hk: dlg.hotkey_captured(hk)
            )
        )

        dlg.move(
            self.x() + (self.width() - dlg.width()) // 2,
            self.y() + (self.height() - dlg.height()) // 2,
        )
        try:
            apply_dark_titlebar(int(dlg.winId()))
        except Exception:
            pass

        dlg.exec()
        self._settings_dialog = None

    # ── App startup ───────────────────────────────────────────────── #

    def _on_startup(self) -> None:
        try:
            self._hotkeys.register(self._config.hotkey)
        except Exception as exc:
            LOGGER.exception("Failed to register hotkey")
            self._set_status(f"Hotkey unavailable: {exc}")
        self._engine_loading = True
        self._engine.load_async(
            on_ready=lambda: self._signals.engine_loaded.emit(),
            on_error=lambda msg: self._signals.engine_preload_error.emit(msg),
        )

    # ── Engine lifecycle ──────────────────────────────────────────── #

    def _load_engine_for_recording(self) -> None:
        self._start_on_ready = True
        self._text_target = self._capture_target()
        self._set_text("")
        self._set_status("Preparing speech model...")
        self._set_record_enabled(False)
        if self._engine_loading:
            return
        self._engine_loading = True
        self._engine.load_async(
            on_ready=lambda: self._signals.engine_loaded.emit(),
            on_error=lambda msg: self._signals.engine_error.emit(msg),
        )

    def _on_engine_loaded(self) -> None:
        self._engine_loading = False
        self._recorder.log_devices()
        if self._meeting_active or self._meeting_loading:
            # Meeting mode owns the record-enabled state and status line.
            return
        self._set_record_enabled(True)
        if self._start_on_ready:
            self._start_on_ready = False
            self._start_recording(capture_target=False)
        else:
            self._set_status("Ready to record")

    def _on_engine_preload_error(self, msg: str) -> None:
        self._engine_loading = False
        LOGGER.warning("Engine preload failed: %s", msg)
        if self._start_on_ready:
            self._start_on_ready = False
            self._set_record_enabled(True)
            self._set_status(msg[:80])

    def _on_engine_error(self, msg: str) -> None:
        self._engine_loading = False
        self._start_on_ready = False
        LOGGER.error("Engine load failed: %s", msg)
        self._set_record_enabled(True)
        self._set_status(msg[:80])

    # ── Config toggles ────────────────────────────────────────────── #

    def _on_polish_toggle(self, checked: bool) -> None:
        self._config.polish = checked
        self._config.save()

    def _on_translate_toggle(self, checked: bool) -> None:
        self._config.translate = checked
        self._config.save()

    # ── Meeting translation mode ──────────────────────────────────── #

    def _on_meeting_toggle(self, checked: bool) -> None:
        if checked == self._meeting_active:
            return
        self._meeting_active = checked
        self._main_view.set_meeting_checked(checked)
        self._compact_bar.set_meeting(checked)
        if checked:
            self._start_meeting_mode()
        else:
            self._stop_meeting_mode()

    def _toggle_meeting_compact(self) -> None:
        """Called from compact bar button — toggles meeting mode."""
        new_state = not self._meeting_active
        self._main_view.set_meeting_checked(new_state)
        self._on_meeting_toggle(new_state)

    def _start_meeting_mode(self) -> None:
        # Disable recording while meeting mode is loading/active
        self._set_record_enabled(False)

        if self._meeting_pipeline is None:
            # First activation — create pipeline and load models
            self._meeting_pipeline = MeetingPipeline()
            self._subtitle_bar = SubtitleBar()
            self._meeting_pipeline.subtitle_ready.connect(
                self._subtitle_bar.show_subtitle
            )
            self._meeting_pipeline.subtitle_partial.connect(
                self._subtitle_bar.show_partial
            )
            self._meeting_pipeline.speech_started.connect(
                self._subtitle_bar.show_listening
            )
            self._meeting_pipeline.status_changed.connect(self._set_status)
            self._meeting_loading = True
            self._meeting_pipeline.load_async(
                on_ready=lambda: self._signals.meeting_loaded.emit(),
                on_error=lambda msg: self._signals.meeting_load_error.emit(msg),
            )
        elif self._meeting_pipeline.ready and self._subtitle_bar is not None:
            self._meeting_pipeline.start()
            self._subtitle_bar.show()
            self._set_status("Meeting translation active")

    def _stop_meeting_mode(self) -> None:
        if self._meeting_pipeline is not None and self._meeting_pipeline.ready:
            self._meeting_pipeline.stop()
        if self._subtitle_bar is not None:
            self._subtitle_bar.hide()
        if not self._meeting_loading:
            self._set_record_enabled(True)
            self._set_status("Ready to record")

    def _on_meeting_loaded(self) -> None:
        self._meeting_loading = False
        if (
            self._meeting_active
            and self._meeting_pipeline is not None
            and self._subtitle_bar is not None
        ):
            self._meeting_pipeline.start()
            self._subtitle_bar.show()
            self._set_status("Meeting translation active")
        else:
            # User toggled off while models were loading
            self._set_record_enabled(True)
            self._set_status("Ready to record")

    def _on_meeting_load_error(self, msg: str) -> None:
        self._meeting_loading = False
        self._meeting_active = False
        self._meeting_pipeline = None
        self._subtitle_bar = None
        self._main_view.set_meeting_checked(False)
        self._compact_bar.set_meeting(False)
        self._set_record_enabled(True)
        self._set_status(f"Meeting load failed: {msg[:55]}")

    # ── Hotkey capture ────────────────────────────────────────────── #

    def _on_hotkey_trigger(self) -> None:
        LOGGER.info("Global hotkey triggered")
        self._signals.hotkey_triggered.emit()

    def _start_hotkey_capture(
        self, on_done: Callable[[str | None], None] | None = None
    ) -> None:
        """Begin capturing a new hotkey combination.

        ``on_done(hotkey)`` is called on the main thread once capture
        completes (``hotkey`` is None if the user cancelled).
        """
        self._set_record_enabled(False)
        self._set_status("Press a key combination...")
        self._hotkeys.unregister()
        self._hotkeys.capture_async(
            on_captured=lambda hk: self._signals.hotkey_captured.emit(hk),
            on_blocked=lambda: self._signals.hotkey_blocked.emit(),
        )
        if on_done is not None:
            def _once(hk: object) -> None:
                self._signals.hotkey_captured.disconnect(_once)
                on_done(hk)  # type: ignore[arg-type]
            self._signals.hotkey_captured.connect(_once)

    def _finish_hotkey_capture(self, hotkey: object) -> None:
        hk: str | None = hotkey  # type: ignore[assignment]
        if hk is None:
            try:
                self._hotkeys.register(self._config.hotkey)
                self._set_status("Ready")
            except Exception as exc:
                LOGGER.exception("Failed to re-register hotkey after cancel")
                self._set_status(f"Hotkey unavailable: {exc}")
        else:
            self._config.hotkey = hk
            self._config.save()
            try:
                self._hotkeys.register(hk)
                self._set_status("Ready")
            except Exception as exc:
                LOGGER.exception("Failed to register captured hotkey")
                self._set_status(f"Hotkey unavailable: {exc}")
        self._set_record_enabled(True)

    # ── Recording ─────────────────────────────────────────────────── #

    def _capture_target(self) -> TextInjectionTarget:
        target = capture_text_target()
        if target.foreground_hwnd in self._own_hwnds():
            LOGGER.warning("capture_text_target returned TypeLess own window, ignoring")
            return TextInjectionTarget()
        LOGGER.info(
            "Captured target: foreground_hwnd=%s focus_hwnd=%s",
            target.foreground_hwnd,
            target.focus_hwnd,
        )
        return target

    def _toggle_recording(self) -> None:
        if self._meeting_active or self._meeting_loading:
            self._set_status("Recording disabled during meeting mode")
            return  # dictation is disabled while meeting translation runs
        LOGGER.info(
            "Toggle recording requested: recording=%s processing=%s engine_ready=%s",
            self._recorder.recording,
            self._processing,
            self._engine.ready,
        )
        if self._recorder.recording:
            self._stop_recording()
        elif self._processing:
            self._set_status("Still processing previous recording...")
            return  # ignore hotkey while transcription/pipeline is running
        elif self._engine.ready:
            self._start_recording()
        else:
            self._load_engine_for_recording()

    def _start_recording(self, capture_target: bool = True) -> None:
        if capture_target:
            self._text_target = self._capture_target()
        self._recorder.start()
        play_start()
        self._main_view.set_recording(True)
        self._compact_bar.set_recording(True)
        self._set_status("Recording...")
        self._set_text("")
        threading.Thread(target=self._record_loop, daemon=True).start()

    def _stop_recording(self) -> None:
        self._recorder.stop()
        self._processing = True
        play_stop()
        self._main_view.set_recording(False)
        self._compact_bar.set_recording(False)
        self._set_record_enabled(False)
        self._set_status("Processing...")

    def _record_loop(self) -> None:
        try:
            audio = self._recorder.record_until_stopped()
        except Exception as exc:
            LOGGER.exception("Recording failed")
            self._signals.recording_error.emit(exc)
            return

        if audio.size == 0:
            self._signals.transcription_done.emit("")
            return

        import numpy as _np
        duration_s = len(audio) / self._engine.SAMPLE_RATE
        rms = float(_np.sqrt(_np.mean(audio ** 2)))
        LOGGER.info("_record_loop: duration=%.2fs rms=%.4f", duration_s, rms)
        if rms < 0.001:
            LOGGER.warning("_record_loop: microphone signal is zero — device not transmitting")
            self._signals.status_warning.emit("No mic signal")
            return
        if duration_s < 0.3 or rms < 0.008:
            LOGGER.info("_record_loop: audio too short/quiet, skipping")
            self._signals.transcription_done.emit("")
            return

        self._engine.transcribe_async(
            audio=audio,
            on_result=lambda text: self._signals.transcription_done.emit(text),
            on_error=lambda msg: self._signals.transcription_error.emit(msg),
        )

    # ── Pipeline ──────────────────────────────────────────────────── #

    def _on_transcribed(self, text: str) -> None:
        """Build the processing pipeline from current config and kick it off.

        Pipeline order: Polish → Translate → _finish
        To add a new step: create a processor, add a config flag, and
        append ``(status_label, processor)`` below.
        """
        api_key = self._config.dashscope_api_key
        pipeline: list[tuple[str, Any]] = []

        if self._config.polish and api_key:
            pipeline.append(("Polishing...", Polisher(api_key, self._config.polish_model)))
        if self._config.translate and api_key:
            pipeline.append(("Translating...", Translator(api_key, self._config.translate_model)))

        self._run_pipeline(text, pipeline)

    def _run_pipeline(self, text: str, steps: list) -> None:
        """Advance one pipeline step, or call _finish when all done."""
        if not steps or not text:
            self._finish(text)
            return

        status, processor = steps[0]
        remaining = steps[1:]
        self._set_status(status)
        processor.process_async(
            text=text,
            on_result=lambda t: self._signals.pipeline_step.emit(t, remaining),
            on_error=lambda m: self._signals.pipeline_error.emit(m, status),
        )

    def _on_pipeline_error(self, msg: str, step: str) -> None:
        self._reset_record_ui()
        self._set_status(f"{step.rstrip('.').lower()} failed: {msg[:55]}")

    def _on_transcription_error(self, msg: str) -> None:
        self._reset_record_ui()
        self._set_status(f"Transcription failed: {msg[:60]}")

    def _on_recording_error(self, exc: object) -> None:
        self._reset_record_ui()
        self._set_status(f"Recording failed: {exc}")

    def _on_status_warning(self, msg: str) -> None:
        self._reset_record_ui()
        self._set_status(msg)

    def _reset_record_ui(self) -> None:
        self._processing = False
        self._main_view.set_recording(False)
        self._compact_bar.set_recording(False)
        self._set_record_enabled(True)

    def _finish(self, text: str) -> None:
        self._reset_record_ui()
        if text:
            text = format_apply(text, self._config.format_mode)
            self._set_text(text)
            self._set_status("Injecting...")
            QTimer.singleShot(150, lambda: self._inject(text))
        else:
            self._set_status("(nothing heard)")

    # ── Text injection ────────────────────────────────────────────── #

    def _inject(self, text: str) -> None:
        if not self._text_target.has_window:
            LOGGER.warning("No valid target window captured, skipping injection")
            self._set_status("No target – place cursor in another window first")
            return
        if self._text_target.focus_hwnd:
            LOGGER.info("PostMessage to focus_hwnd=%s", self._text_target.focus_hwnd)
            self._do_inject(text)
        else:
            LOGGER.info("Restoring foreground to %s", self._text_target.foreground_hwnd)
            self._text_target.restore()
            QTimer.singleShot(80, lambda: self._do_inject(text))

    def _do_inject(self, text: str) -> None:
        try:
            self._text_target.inject(text)
            self._set_status("Ready")
        except Exception as exc:
            LOGGER.exception("Text injection failed")
            self._set_status(f"Injection failed: {exc}")

    # ── Dual-view helpers ─────────────────────────────────────────── #

    def _set_status(self, text: str) -> None:
        self._main_view.set_status(text)
        self._compact_bar.set_status(text)

    def _set_text(self, text: str) -> None:
        self._main_view.set_text(text)

    def _set_record_enabled(self, enabled: bool) -> None:
        self._main_view.set_record_enabled(enabled)
        self._compact_bar.set_record_enabled(enabled)
