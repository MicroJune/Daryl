"""Meeting translation pipeline — audio capture → VAD → ASR → translate → subtitle signal."""
from __future__ import annotations

import logging
import queue
import threading
import time
from collections.abc import Callable

import numpy as np
from PyQt6.QtCore import QObject, pyqtSignal

from typeless.meeting.asr import MeetingASR
from typeless.meeting.loopback import LoopbackCapture
from typeless.meeting.translator import EnZhTranslator
from typeless.meeting.vad import VadSegmenter

LOGGER = logging.getLogger(__name__)

# Cap utterance backlog so a slow ASR run doesn't cause unbounded memory growth.
_MAX_QUEUED_UTTERANCES = 5


class MeetingPipeline(QObject):
    """Orchestrates loopback capture → Silero VAD → Whisper ASR → translation.

    VAD segments the stream into complete utterances before ASR, eliminating
    the fixed-chunk approach that previously split sentences mid-word.
    """

    subtitle_ready = pyqtSignal(str, str)   # (original_text, translated_text)
    speech_started = pyqtSignal()           # VAD detected speech start
    status_changed = pyqtSignal(str)

    def __init__(self, device_index: int | None = None) -> None:
        super().__init__()
        self._capture = LoopbackCapture(device_index)
        self._asr = MeetingASR()
        self._translator = EnZhTranslator()
        self._vad = VadSegmenter(
            on_utterance=self._on_utterance,
            on_speech_start=self._on_speech_start,
        )
        # Queue holds (audio, enqueue_time) so we can measure queue-wait latency.
        self._utterance_queue: queue.Queue[tuple[np.ndarray, float]] = queue.Queue(
            maxsize=_MAX_QUEUED_UTTERANCES
        )
        self._running = False
        self._ready = False
        self._process_thread: threading.Thread | None = None

    # ── Model loading ─────────────────────────────────────────────── #

    @property
    def ready(self) -> bool:
        return self._ready

    def load_async(
        self,
        on_ready: Callable[[], None],
        on_error: Callable[[str], None],
    ) -> None:
        threading.Thread(target=self._load, args=(on_ready, on_error), daemon=True).start()

    def _load(self, on_ready: Callable, on_error: Callable) -> None:
        try:
            self.status_changed.emit("Loading Whisper model...")
            self._asr.load()
            self.status_changed.emit("Loading translation model...")
            self._translator.load()
            self.status_changed.emit("Loading VAD model...")
            self._vad.load()
            self._ready = True
            on_ready()
        except Exception as exc:
            LOGGER.exception("Failed to load meeting models")
            on_error(str(exc))

    # ── Capture lifecycle ─────────────────────────────────────────── #

    def start(self) -> None:
        self._running = True
        self._process_thread = threading.Thread(
            target=self._process_loop, daemon=True
        )
        self._process_thread.start()
        self._capture.start_following(
            on_chunk=self._on_audio_chunk,
            on_device_changed=self._on_capture_device_changed,
            on_device_ready=self._on_capture_device_ready,
        )

    def stop(self) -> None:
        self._running = False
        self._capture.stop()
        self._vad.reset()
        try:
            self._utterance_queue.put_nowait((np.array([], dtype=np.float32), 0.0))
        except queue.Full:
            pass
        if self._process_thread is not None:
            self._process_thread.join(timeout=2.0)
            self._process_thread = None

    # ── Audio ingestion ───────────────────────────────────────────── #

    def _on_audio_chunk(self, audio: np.ndarray) -> None:
        self._vad.process(audio)

    def _on_capture_device_changed(self, device_name: str) -> None:
        # Called from the loopback monitor thread while the stream is closed.
        self._vad.reset()
        LOGGER.info("Meeting loopback switched to %r", device_name)
        self.status_changed.emit("Audio output changed, reconnecting...")

    def _on_capture_device_ready(self, device_name: str) -> None:
        LOGGER.info("Meeting loopback ready on %r", device_name)
        self.status_changed.emit("Meeting translation active")

    def _on_speech_start(self) -> None:
        # Called from the PyAudio callback thread — emit signal to Qt main thread.
        self.speech_started.emit()

    def _on_utterance(self, audio: np.ndarray) -> None:
        # Called from the PyAudio callback thread — must not block.
        try:
            self._utterance_queue.put_nowait((audio, time.perf_counter()))
            LOGGER.debug("Utterance queued (%.2fs audio)", len(audio) / 16_000)
        except queue.Full:
            LOGGER.debug("Utterance queue full, dropping")

    # ── Processing loop (background thread) ───────────────────────── #

    def _process_loop(self) -> None:
        while self._running:
            try:
                audio, t_queued = self._utterance_queue.get(timeout=1.0)
            except queue.Empty:
                continue
            if not self._running or len(audio) == 0:
                break
            self._process_chunk(audio, t_queued)

    def _process_chunk(self, audio: np.ndarray, t_queued: float) -> None:
        audio_dur = len(audio) / 16_000
        t_dequeued = time.perf_counter()
        queue_wait = t_dequeued - t_queued
        LOGGER.info(
            "[TIMING] audio=%.2fs  queue_wait=%.3fs",
            audio_dur, queue_wait,
        )
        try:
            t0 = time.perf_counter()
            text, lang = self._asr.transcribe(audio)
            t_asr = time.perf_counter() - t0
            LOGGER.info("[TIMING] asr=%.3fs  lang=%s  text=%r", t_asr, lang, (text or "")[:60])
            if not text:
                return

            t0 = time.perf_counter()
            if lang == "zh":
                translated = self._asr.translate_to_english(audio)
            else:
                translated = self._translator.translate(text)
            t_translate = time.perf_counter() - t0
            t_total = time.perf_counter() - t_queued
            LOGGER.info(
                "[TIMING] translate=%.3fs  TOTAL_from_queue=%.3fs",
                t_translate, t_total,
            )
            self.subtitle_ready.emit(text, translated)
        except Exception:
            LOGGER.exception("Error in meeting transcription/translation")
