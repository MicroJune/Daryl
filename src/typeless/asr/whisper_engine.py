"""faster-whisper speech recognition engine (lite build)."""

from __future__ import annotations

from collections.abc import Callable
import logging
import threading
from typing import Any

import numpy as np

from typeless.paths import bundled_whisper_model_dir

LOGGER = logging.getLogger(__name__)
REQUIRED_WHISPER_FILES = ("model.bin", "config.json")


class WhisperEngine:
    """Loads the bundled Whisper-base model via faster-whisper and transcribes audio."""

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
            from faster_whisper import WhisperModel

            model_dir = bundled_whisper_model_dir()
            LOGGER.info("_load: model_dir = %s", model_dir)

            missing = [f for f in REQUIRED_WHISPER_FILES if not (model_dir / f).exists()]
            if missing:
                raise RuntimeError(
                    f"Whisper model files missing: {', '.join(missing)}. "
                    f"Run: uv run --group lite python scripts/download_whisper.py"
                )

            self._model = WhisperModel(
                str(model_dir),
                device="cpu",
                compute_type="int8",
            )
            LOGGER.info("_load: whisper model ready")
            on_ready()
        except Exception as exc:
            LOGGER.exception("Failed to load Whisper model")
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
            segments, _ = self._model.transcribe(
                audio,
                language=None,  # auto-detect
            )
            text = "".join(seg.text for seg in segments).strip()
            on_result(text)
        except Exception as exc:
            LOGGER.exception("Transcription failed")
            if on_error:
                on_error(str(exc))
            else:
                on_result("")
