"""WASAPI loopback audio capture — records all system speaker output."""
from __future__ import annotations

import logging
from collections.abc import Callable

import numpy as np

LOGGER = logging.getLogger(__name__)
SAMPLE_RATE = 16_000  # Whisper expects 16 kHz mono

# Cache resample index arrays per (input_len, from_rate, to_rate) so we don't
# allocate two new arrays on every PyAudio callback when resampling is needed.
_resample_cache: dict[tuple[int, int, int], tuple[np.ndarray, np.ndarray]] = {}


class LoopbackCapture:
    """Captures the default system speaker output via WASAPI loopback."""

    _FRAMES_PER_BUFFER = 4096

    def __init__(self, device_index: int | None = None) -> None:
        self._device_index = device_index
        self._pa = None
        self._stream = None
        self._channels = 1
        self._native_rate = SAMPLE_RATE
        self._on_chunk: Callable[[np.ndarray], None] | None = None

    # ── Device helpers ────────────────────────────────────────────── #

    def list_devices(self) -> list[dict]:
        """Return info dicts for all available WASAPI loopback devices."""
        import pyaudiowpatch as pyaudio
        pa = pyaudio.PyAudio()
        result = []
        try:
            for info in pa.get_loopback_device_info_generator():
                result.append({
                    "index": info["index"],
                    "name": info["name"],
                    "channels": max(1, info["maxInputChannels"]),
                    "sample_rate": int(info["defaultSampleRate"]),
                })
        finally:
            pa.terminate()
        return result

    def _resolve_device(self) -> int:
        import pyaudiowpatch as pyaudio
        pa = pyaudio.PyAudio()
        try:
            wasapi = pa.get_host_api_info_by_type(pyaudio.paWASAPI)
            default_out = pa.get_device_info_by_index(wasapi["defaultOutputDevice"])
            for info in pa.get_loopback_device_info_generator():
                if default_out["name"] in info["name"]:
                    return info["index"]
            for info in pa.get_loopback_device_info_generator():
                return info["index"]
        finally:
            pa.terminate()
        raise RuntimeError("No WASAPI loopback device found")

    # ── Lifecycle ─────────────────────────────────────────────────── #

    def start(self, on_chunk: Callable[[np.ndarray], None]) -> None:
        """Open the loopback stream; *on_chunk* receives float32 16 kHz mono chunks."""
        import pyaudiowpatch as pyaudio

        if self._device_index is None:
            self._device_index = self._resolve_device()

        self._on_chunk = on_chunk
        self._pa = pyaudio.PyAudio()
        info = self._pa.get_device_info_by_index(self._device_index)
        self._channels = max(1, info["maxInputChannels"])
        self._native_rate = int(info["defaultSampleRate"])

        self._stream = self._pa.open(
            format=pyaudio.paFloat32,
            channels=self._channels,
            rate=self._native_rate,
            input=True,
            input_device_index=self._device_index,
            frames_per_buffer=self._FRAMES_PER_BUFFER,
            stream_callback=self._callback,
        )
        LOGGER.info(
            "LoopbackCapture started: device=%r rate=%d ch=%d",
            info["name"], self._native_rate, self._channels,
        )

    def stop(self) -> None:
        try:
            if self._stream is not None:
                try:
                    self._stream.stop_stream()
                    self._stream.close()
                except Exception:
                    pass
                self._stream = None
        finally:
            if self._pa is not None:
                try:
                    self._pa.terminate()
                except Exception:
                    pass
                self._pa = None

    # ── PyAudio callback ──────────────────────────────────────────── #

    def _callback(self, data, frame_count, time_info, status):
        import pyaudiowpatch as pyaudio
        # Exceptions must not propagate out of a PyAudio callback — the C layer
        # would swallow them and silently stop the stream.
        try:
            audio = np.frombuffer(data, dtype=np.float32).copy()
            if self._channels > 1:
                audio = audio.reshape(-1, self._channels).mean(axis=1)
            if self._native_rate != SAMPLE_RATE:
                audio = _resample(audio, self._native_rate, SAMPLE_RATE)
            if self._on_chunk is not None:
                self._on_chunk(audio)
        except Exception:
            LOGGER.exception("Error in loopback callback")
        return None, pyaudio.paContinue


def _resample(audio: np.ndarray, from_rate: int, to_rate: int) -> np.ndarray:
    key = (len(audio), from_rate, to_rate)
    if key not in _resample_cache:
        new_len = int(len(audio) * to_rate / from_rate)
        _resample_cache[key] = (
            np.linspace(0, len(audio) - 1, new_len),
            np.arange(len(audio), dtype=np.float32),
        )
    indices, positions = _resample_cache[key]
    return np.interp(indices, positions, audio).astype(np.float32)
