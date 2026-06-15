"""faster-whisper ASR engine for meeting translation."""
from __future__ import annotations

import logging

import numpy as np

LOGGER = logging.getLogger(__name__)


class MeetingASR:
    """Wraps faster-whisper for real-time speech recognition."""

    def __init__(self, model_size: str = "base") -> None:
        self._model_size = model_size
        self._model = None

    def load(self) -> None:
        from faster_whisper import WhisperModel
        device = "cuda" if _cuda_available() else "cpu"
        compute = "float16" if device == "cuda" else "int8"
        LOGGER.info("Loading faster-whisper %s on %s/%s", self._model_size, device, compute)
        self._model = WhisperModel(self._model_size, device=device, compute_type=compute)
        LOGGER.info("faster-whisper ready")

    def transcribe(self, audio: np.ndarray, fast: bool = False) -> tuple[str, str]:
        """Return (transcript, language_code). audio: float32 16 kHz mono.

        ``fast=True`` uses greedy decoding for low-latency partial subtitles;
        the default beam search is kept for final, full-quality results.
        Silero VAD already trims utterances upstream, so Whisper's own
        vad_filter pass is skipped.
        """
        segments, info = self._model.transcribe(
            audio,
            task="transcribe",
            beam_size=1 if fast else 5,
            condition_on_previous_text=False,
            without_timestamps=True,
        )
        text = " ".join(s.text.strip() for s in segments)
        return text.strip(), info.language


def _cuda_available() -> bool:
    try:
        import torch
        return torch.cuda.is_available()
    except ImportError:
        return False
