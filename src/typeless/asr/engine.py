"""FunASR/SenseVoice speech recognition engine."""

from __future__ import annotations

from collections.abc import Callable
import logging
import os
import re
import threading
from typing import Any

import numpy as np

from typeless.asr.model_paths import resolve_model_dir
from typeless.paths import user_cache_dir
from typeless.platform.windows import available_physical_memory_mb

LOGGER = logging.getLogger(__name__)
SENSE_TAG_RE = re.compile(r"<\|[^|]+\|>")
MIN_AVAILABLE_MEMORY_MB = 3_000


class SenseVoiceEngine:
    """Loads the bundled SenseVoiceSmall model and transcribes audio."""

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
            LOGGER.info("_load: checking available memory")
            available_memory = available_physical_memory_mb()
            LOGGER.info("_load: available memory = %d MB", available_memory)
            if available_memory != 0 and available_memory < MIN_AVAILABLE_MEMORY_MB:
                raise RuntimeError(
                    "Not enough memory to load the speech model. "
                    "Close other apps and try again."
                )

            model_dir = resolve_model_dir()
            LOGGER.info("_load: model_dir = %s", model_dir)

            cache_dir = user_cache_dir() / "modelscope"
            cache_dir.mkdir(parents=True, exist_ok=True)
            os.environ.setdefault("MODELSCOPE_CACHE", str(cache_dir))
            os.environ.setdefault("MODELSCOPE_OFFLINE", "1")

            LOGGER.info("_load: importing torch")
            try:
                import torch
                LOGGER.info("_load: torch imported, version=%s", torch.__version__)
                device = "cuda" if torch.cuda.is_available() else "cpu"
            except ImportError as e:
                LOGGER.warning("_load: torch import failed (%s), using cpu", e)
                device = "cpu"

            LOGGER.info("_load: device=%s, importing funasr", device)
            from funasr import AutoModel
            LOGGER.info("_load: funasr imported, loading model")

            self._model = AutoModel(
                model=str(model_dir),
                disable_update=True,
                device=device,
            )
            LOGGER.info("_load: model ready")
            on_ready()
        except Exception as exc:
            LOGGER.exception("Failed to load speech model")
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
            LOGGER.info(
                "_transcribe: audio len=%d (%.2fs), RMS=%.4f",
                len(audio),
                len(audio) / self.SAMPLE_RATE,
                float(np.sqrt(np.mean(audio ** 2))) if len(audio) else 0.0,
            )
            results = self._model.generate(
                input=audio,
                cache={},
                language="auto",
                use_itn=True,
                batch_size_s=60,
            )
            raw = results[0]["text"] if results else ""
            LOGGER.info("_transcribe: raw=%r  stripped=%r", raw, strip_sense_tags(raw))
            on_result(strip_sense_tags(raw))
        except Exception as exc:
            LOGGER.exception("Transcription failed")
            if on_error:
                on_error(str(exc))
            else:
                on_result("")


def strip_sense_tags(text: str) -> str:
    return SENSE_TAG_RE.sub("", text).strip()
