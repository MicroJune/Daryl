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

    def transcribe(self, audio: np.ndarray) -> tuple[str, str]:
        """Return (transcript, language_code). audio: float32 16 kHz mono."""
        segments, info = self._model.transcribe(
            audio,
            task="transcribe",
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 400},
        )
        text = " ".join(s.text.strip() for s in segments)
        return text.strip(), info.language

    def translate_to_english(self, audio: np.ndarray) -> str:
        """Transcribe and translate any language to English (Whisper built-in)."""
        segments, _ = self._model.transcribe(
            audio,
            task="translate",
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 400},
        )
        return " ".join(s.text.strip() for s in segments).strip()


def _cuda_available() -> bool:
    try:
        import torch
        return torch.cuda.is_available()
    except ImportError:
        return False
