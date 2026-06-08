"""Vosk offline speech recognition engine (Windows 7 compatible)."""

from __future__ import annotations

from collections.abc import Callable
import json
import logging
import threading
from typing import Any

import numpy as np

from typeless.paths import bundled_vosk_model_dir

LOGGER = logging.getLogger(__name__)


class VoskEngine:
    """Offline ASR engine using Vosk with a bundled language model."""

    SAMPLE_RATE = 16_000

    def __init__(self) -> None:
        self._model: Any = None

    @property
    def ready(self) -> bool:
        return self._model is not None

    def load_async(
        self,
        on_ready: Callable[[], Any],
        on_error: Callable[[str], Any],
    ) -> None:
        threading.Thread(
            target=self._load,
            args=(on_ready, on_error),
            daemon=True,
        ).start()

    def transcribe_async(
        self,
        audio: np.ndarray,
        on_result: Callable[[str], Any],
        on_error: Callable[[str], Any] | None = None,
    ) -> None:
        threading.Thread(
            target=self._transcribe,
            args=(audio, on_result, on_error),
            daemon=True,
        ).start()

    def _load(
        self,
        on_ready: Callable[[], Any],
        on_error: Callable[[str], Any],
    ) -> None:
        try:
            from vosk import Model, SetLogLevel

            SetLogLevel(-1)
            model_dir = bundled_vosk_model_dir()
            LOGGER.info("_load: model_dir = %s", model_dir)

            if not model_dir.exists():
                raise RuntimeError(
                    f"Vosk model not found: {model_dir}\n"
                    "Run: python scripts/download_vosk_model.py"
                )

            self._model = Model(model_path=str(model_dir))
            LOGGER.info("_load: vosk model ready")
            on_ready()
        except Exception as exc:
            LOGGER.exception("Failed to load Vosk model")
            on_error(str(exc))

    def _transcribe(
        self,
        audio: np.ndarray,
        on_result: Callable[[str], Any],
        on_error: Callable[[str], Any] | None = None,
    ) -> None:
        if self._model is None:
            on_result("")
            return

        try:
            from vosk import KaldiRecognizer

            rec = KaldiRecognizer(self._model, self.SAMPLE_RATE)
            # Convert float32 PCM [-1, 1] to int16 bytes that Vosk expects
            pcm = (audio * 32767.0).clip(-32768, 32767).astype(np.int16).tobytes()
            rec.AcceptWaveform(pcm)
            result = json.loads(rec.FinalResult())
            # Chinese Vosk models output space-separated characters; remove spaces
            text = result.get("text", "").replace(" ", "")
            on_result(text)
        except Exception as exc:
            LOGGER.exception("Transcription failed")
            if on_error:
                on_error(str(exc))
            else:
                on_result("")
