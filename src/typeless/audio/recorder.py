"""Microphone recording wrapper."""

from __future__ import annotations

import logging

import numpy as np
import sounddevice as sd

LOGGER = logging.getLogger(__name__)


class AudioRecorder:
    def __init__(self, sample_rate: int, blocksize: int = 1024) -> None:
        self._sample_rate = sample_rate
        self._blocksize = blocksize
        self._recording = False
        self._chunks: list[np.ndarray] = []

    @property
    def recording(self) -> bool:
        return self._recording

    def start(self) -> None:
        self._recording = True
        self._chunks.clear()

    def stop(self) -> None:
        self._recording = False

    def log_devices(self) -> None:
        try:
            devs = sd.query_devices()
            default_in = sd.default.device[0]
            LOGGER.info("Available input devices:")
            for i in range(len(devs)):
                d = devs[i]
                if d["max_input_channels"] > 0:
                    marker = " <-- DEFAULT" if i == default_in else ""
                    LOGGER.info("  [%d] %s%s", i, d["name"], marker)
        except Exception as exc:
            LOGGER.warning("Failed to list audio devices: %s", exc)

    def record_until_stopped(self) -> np.ndarray:
        default_dev = sd.query_devices(kind="input")
        LOGGER.info(
            "record_until_stopped: device=%r sr=%d",
            default_dev.get("name") if isinstance(default_dev, dict) else default_dev,
            self._sample_rate,
        )
        try:
            with sd.RawInputStream(
                samplerate=self._sample_rate,
                blocksize=self._blocksize,
                dtype="int16",
                channels=1,
            ) as stream:
                while self._recording:
                    data, _ = stream.read(self._blocksize)
                    chunk = (
                        np.frombuffer(bytes(data), dtype=np.int16).astype(np.float32)
                        / 32768.0
                    )
                    self._chunks.append(chunk)
        finally:
            self._recording = False  # always reset so recording property stays consistent

        if not self._chunks:
            LOGGER.info("record_until_stopped: no audio captured (0 chunks)")
            return np.array([], dtype=np.float32)
        audio = np.concatenate(self._chunks)
        duration_s = len(audio) / self._sample_rate
        rms = float(np.sqrt(np.mean(audio ** 2)))
        LOGGER.info(
            "record_until_stopped: captured %.2fs, %d chunks, RMS=%.4f",
            duration_s, len(self._chunks), rms,
        )
        return audio
