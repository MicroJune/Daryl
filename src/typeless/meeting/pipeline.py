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
from typeless.meeting.translator import NllbTranslator
from typeless.meeting.vad import VadSegmenter

LOGGER = logging.getLogger(__name__)

# Cap utterance backlog so a slow ASR run doesn't cause unbounded memory growth.
_MAX_QUEUED_UTTERANCES = 5
# How often the process loop checks for in-progress speech to show as a
# partial subtitle while waiting for a complete utterance.
_PARTIAL_POLL_S = 0.05


class MeetingPipeline(QObject):
    """Orchestrates loopback capture → Silero VAD → Whisper ASR → translation.

    VAD segments the stream into complete utterances before ASR, eliminating
    the fixed-chunk approach that previously split sentences mid-word.
    """

    subtitle_ready = pyqtSignal(str, str)    # (original_text, translated_text)
    subtitle_partial = pyqtSignal(str, str)  # in-progress (original, translated)
    speech_started = pyqtSignal()            # VAD detected speech start
    status_changed = pyqtSignal(str)

    def __init__(self, device_index: int | None = None) -> None:
        super().__init__()
        self._capture = LoopbackCapture(device_index)
        self._asr = MeetingASR()
        self._translator = NllbTranslator()
        self._vad = VadSegmenter(
            on_utterance=self._on_utterance,
            on_speech_start=self._on_speech_start,
            on_partial=self._on_partial,
        )
        # Queue holds (audio, enqueue_time) so we can measure queue-wait latency.
        self._utterance_queue: queue.Queue[tuple[np.ndarray, float]] = queue.Queue(
            maxsize=_MAX_QUEUED_UTTERANCES
        )
        # Latest in-progress speech buffer; only processed while no complete
        # utterance is pending, so partials never delay final results.
        self._partial_lock = threading.Lock()
        self._partial_audio: np.ndarray | None = None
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
            if self._translator.needs_conversion:
                self.status_changed.emit("Downloading translation model (one-time)...")
            else:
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
        # The complete utterance supersedes any pending partial of it.
        with self._partial_lock:
            self._partial_audio = None
        try:
            self._utterance_queue.put_nowait((audio, time.perf_counter()))
            LOGGER.debug("Utterance queued (%.2fs audio)", len(audio) / 16_000)
        except queue.Full:
            # Drop the oldest utterance so subtitles stay current, not stale.
            try:
                self._utterance_queue.get_nowait()
                LOGGER.warning("Utterance queue full — dropped oldest utterance")
            except queue.Empty:
                pass
            try:
                self._utterance_queue.put_nowait((audio, time.perf_counter()))
            except queue.Full:
                LOGGER.warning("Utterance queue still full, dropping")

    def _on_partial(self, audio: np.ndarray) -> None:
        # Called from the PyAudio callback thread — must not block.
        # Latest-wins: only the most recent in-progress buffer matters.
        with self._partial_lock:
            self._partial_audio = audio

    # ── Processing loop (background thread) ───────────────────────── #

    def _process_loop(self) -> None:
        while self._running:
            try:
                audio, t_queued = self._utterance_queue.get(timeout=_PARTIAL_POLL_S)
            except queue.Empty:
                partial = self._take_partial()
                if partial is not None:
                    self._process_partial(partial)
                continue
            if not self._running or len(audio) == 0:
                break
            # A final utterance supersedes any partial still waiting.
            with self._partial_lock:
                self._partial_audio = None
            self._process_chunk(audio, t_queued)

    def _translate(self, text: str, lang: str, fast: bool = False) -> str:
        """Chinese speech → English subtitle; everything else → Chinese."""
        tgt = "en" if lang == "zh" else "zh"
        return self._translator.translate(text, src=lang, tgt=tgt, fast=fast)

    def _take_partial(self) -> np.ndarray | None:
        with self._partial_lock:
            audio = self._partial_audio
            self._partial_audio = None
        return audio

    def _process_partial(self, audio: np.ndarray) -> None:
        try:
            t0 = time.perf_counter()
            text, lang = self._asr.transcribe(audio, fast=True)
            if not text:
                return
            translated = self._translate(text, lang, fast=True)
            LOGGER.info(
                "[TIMING] partial=%.3fs  audio=%.2fs  lang=%s",
                time.perf_counter() - t0, len(audio) / 16_000, lang,
            )
            # If the final utterance arrived while we were transcribing,
            # it supersedes this partial — don't show stale text.
            if not self._utterance_queue.empty():
                return
            self.subtitle_partial.emit(text, translated)
        except Exception:
            LOGGER.exception("Error in partial transcription")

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
            translated = self._translate(text, lang)
            t_translate = time.perf_counter() - t0
            t_total = time.perf_counter() - t_queued
            LOGGER.info(
                "[TIMING] translate=%.3fs  TOTAL_from_queue=%.3fs",
                t_translate, t_total,
            )
            self.subtitle_ready.emit(text, translated)
        except Exception:
            LOGGER.exception("Error in meeting transcription/translation")
