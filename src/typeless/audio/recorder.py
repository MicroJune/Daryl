"""Microphone recording wrapper."""

from __future__ import annotations

import numpy as np
import sounddevice as sd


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

    def record_until_stopped(self) -> np.ndarray:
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
            return np.array([], dtype=np.float32)
        return np.concatenate(self._chunks)
