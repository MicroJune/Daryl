"""Silero-VAD based speech segmenter — emits complete utterances instead of fixed chunks."""
from __future__ import annotations

import logging
from collections.abc import Callable

import numpy as np

LOGGER = logging.getLogger(__name__)

_SAMPLE_RATE = 16_000
_VAD_CHUNK = 512           # silero requires exactly 512 samples at 16 kHz
_MAX_SPEECH_S = 15.0       # force-flush if a single utterance exceeds this
_MAX_SPEECH_SAMPLES = int(_MAX_SPEECH_S * _SAMPLE_RATE)


class VadSegmenter:
    """Wraps Silero VAD to detect sentence boundaries in a real-time audio stream.

    Call ``load()`` once, then feed raw 16 kHz float32 chunks via ``process()``.
    ``on_utterance`` is called with each complete utterance (speech + padding).
    ``on_speech_start`` is called as soon as VAD detects the beginning of speech.
    """

    def __init__(
        self,
        on_utterance: Callable[[np.ndarray], None],
        on_speech_start: Callable[[], None] | None = None,
    ) -> None:
        self._on_utterance = on_utterance
        self._on_speech_start = on_speech_start
        self._vad_iter = None
        self._torch = None
        self._pending = np.array([], dtype=np.float32)
        self._speech: list[np.ndarray] = []
        self._speech_len = 0
        self._in_speech = False

    # ── Lifecycle ─────────────────────────────────────────────────── #

    def load(self) -> None:
        import torch
        from silero_vad import VADIterator, load_silero_vad
        self._torch = torch
        model = load_silero_vad()
        self._vad_iter = VADIterator(
            model,
            threshold=0.3,
            sampling_rate=_SAMPLE_RATE,
            min_silence_duration_ms=600,
            speech_pad_ms=200,
        )
        LOGGER.info("Silero VAD ready")

    def reset(self) -> None:
        self._pending = np.array([], dtype=np.float32)
        self._speech = []
        self._speech_len = 0
        self._in_speech = False
        if self._vad_iter is not None:
            self._vad_iter.reset_states()

    # ── Audio ingestion ────────────────────────────────────────────── #

    def process(self, audio: np.ndarray) -> None:
        """Feed a chunk of 16 kHz float32 mono audio."""
        self._pending = np.concatenate([self._pending, audio])
        while len(self._pending) >= _VAD_CHUNK:
            chunk = self._pending[:_VAD_CHUNK]
            self._pending = self._pending[_VAD_CHUNK:]
            self._feed(chunk)

    def _feed(self, chunk: np.ndarray) -> None:
        event = self._vad_iter(self._torch.from_numpy(chunk))
        if event:
            if "start" in event:
                LOGGER.debug("VAD speech start")
                self._in_speech = True
                self._speech = []
                self._speech_len = 0
                if self._on_speech_start is not None:
                    self._on_speech_start()
            if "end" in event and self._speech:
                LOGGER.debug("VAD speech end")
                self._flush()
                self._in_speech = False

        if self._in_speech:
            self._speech.append(chunk)
            self._speech_len += len(chunk)
            if self._speech_len >= _MAX_SPEECH_SAMPLES:
                self._flush()

    def _flush(self) -> None:
        if not self._speech:
            return
        utterance = np.concatenate(self._speech)
        self._speech = []
        self._speech_len = 0
        LOGGER.debug("VAD utterance %.1fs", len(utterance) / _SAMPLE_RATE)
        self._on_utterance(utterance)
