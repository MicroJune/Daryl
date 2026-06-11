"""WASAPI loopback audio capture — records all system speaker output."""
from __future__ import annotations

import logging
import threading
import time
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
    _DEVICE_CHECK_INTERVAL_S = 1.0

    def __init__(self, device_index: int | None = None) -> None:
        self._requested_device_index = device_index
        self._device_index: int | None = None
        self._device_name = ""
        self._pa = None
        self._stream = None
        self._channels = 1
        self._native_rate = SAMPLE_RATE
        self._on_chunk: Callable[[np.ndarray], None] | None = None
        self._on_device_changed: Callable[[str], None] | None = None
        self._on_device_ready: Callable[[str], None] | None = None
        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._monitor_thread: threading.Thread | None = None
        self._stream_generation = 0
        self._retired_handles: list[tuple[object | None, object | None, str]] = []
        self._last_level_log = 0.0
        self._last_callback_at = 0.0
        self._callback_error = False
        self._saw_signal = False
        self._last_stale_log = 0.0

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
                    "channels": _device_channels(info),
                    "sample_rate": int(info["defaultSampleRate"]),
                })
        finally:
            pa.terminate()
        return result

    def _resolve_device(self) -> dict:
        import pyaudiowpatch as pyaudio
        pa = pyaudio.PyAudio()
        try:
            if self._requested_device_index is not None:
                info = pa.get_device_info_by_index(self._requested_device_index)
                if info.get("isLoopbackDevice"):
                    return info
                return pa.get_wasapi_loopback_analogue_by_dict(info)

            try:
                return pa.get_default_wasapi_loopback()
            except (AttributeError, LookupError, OSError, ValueError) as exc:
                LOGGER.warning("Default WASAPI loopback lookup failed: %s", exc)

            default_out = pa.get_default_wasapi_device(d_out=True)
            for info in pa.get_loopback_device_info_generator():
                if default_out["name"] in info["name"]:
                    return info
            for info in pa.get_loopback_device_info_generator():
                LOGGER.warning(
                    "Falling back to first WASAPI loopback device: %r",
                    info["name"],
                )
                return info
        finally:
            pa.terminate()
        raise RuntimeError("No WASAPI loopback device found")

    # ── Lifecycle ─────────────────────────────────────────────────── #

    def start(self, on_chunk: Callable[[np.ndarray], None]) -> None:
        """Open the loopback stream; *on_chunk* receives float32 16 kHz mono chunks."""
        self.start_following(on_chunk=on_chunk)

    def start_following(
        self,
        on_chunk: Callable[[np.ndarray], None],
        on_device_changed: Callable[[str], None] | None = None,
        on_device_ready: Callable[[str], None] | None = None,
    ) -> None:
        """Open loopback capture and follow default output changes when enabled."""
        self.stop()
        with self._lock:
            self._on_chunk = on_chunk
            self._on_device_changed = on_device_changed
            self._on_device_ready = on_device_ready
            self._last_level_log = 0.0
            self._last_callback_at = 0.0
            self._callback_error = False
            self._saw_signal = False
            self._stop_event.clear()
            self._open_stream(self._resolve_device())
            if self._requested_device_index is None:
                self._monitor_thread = threading.Thread(
                    target=self._monitor_default_device,
                    name="TypeLessLoopbackMonitor",
                    daemon=True,
                )
                self._monitor_thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        thread = self._monitor_thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2.0)
        self._monitor_thread = None
        with self._lock:
            self._close_stream()
            self._on_chunk = None
            self._on_device_changed = None
            self._on_device_ready = None

    def _open_stream(self, info: dict) -> None:
        import pyaudiowpatch as pyaudio

        self._pa = pyaudio.PyAudio()
        self._device_index = info["index"]
        self._device_name = str(info["name"])
        self._channels = _device_channels(info)
        self._native_rate = int(info["defaultSampleRate"])
        self._last_callback_at = time.monotonic()
        self._callback_error = False
        self._stream_generation += 1
        generation = self._stream_generation
        try:
            self._stream = self._pa.open(
                format=pyaudio.paFloat32,
                channels=self._channels,
                rate=self._native_rate,
                input=True,
                input_device_index=self._device_index,
                frames_per_buffer=self._FRAMES_PER_BUFFER,
                stream_callback=lambda data, frame_count, time_info, status: self._callback(
                    data,
                    frame_count,
                    time_info,
                    status,
                    generation,
                ),
            )
        except Exception:
            self._close_stream()
            self._device_index = None
            self._device_name = ""
            raise
        LOGGER.info(
            "LoopbackCapture started: device=[%s] %r rate=%d ch=%d input_ch=%s output_ch=%s",
            self._device_index,
            self._device_name,
            self._native_rate,
            self._channels,
            info.get("maxInputChannels"),
            info.get("maxOutputChannels"),
        )

    def _close_stream(self) -> None:
        self._stream_generation += 1
        if self._stream is not None:
            try:
                self._stream.stop_stream()
                self._stream.close()
            except Exception:
                pass
            self._stream = None
        if self._pa is not None:
            try:
                self._pa.terminate()
            except Exception:
                pass
            self._pa = None

    def _retire_stream_without_closing(self) -> None:
        self._stream_generation += 1
        if self._pa is not None or self._stream is not None:
            self._retired_handles.append((self._pa, self._stream, self._device_name))
        self._pa = None
        self._stream = None

    def _monitor_default_device(self) -> None:
        last_error_log = 0.0
        while not self._stop_event.wait(self._DEVICE_CHECK_INTERVAL_S):
            try:
                info = self._resolve_device()
            except Exception as exc:
                now = time.monotonic()
                if now - last_error_log >= 5.0:
                    last_error_log = now
                    LOGGER.warning("Waiting for WASAPI loopback device: %s", exc)
                continue
            with self._lock:
                if self._stop_event.is_set():
                    return
                reason = self._reconnect_reason(info)
                if reason is None:
                    continue
                old_index = self._device_index
                old_name = self._device_name
                callback = self._on_device_changed
                LOGGER.info(
                    "Reconnecting loopback (%s): old=[%s] %r -> new=[%s] %r",
                    reason,
                    old_index,
                    old_name,
                    info["index"],
                    info["name"],
                )
                self._retire_stream_without_closing()
                self._last_level_log = 0.0
                self._last_callback_at = 0.0
                self._callback_error = False
                self._saw_signal = False

            if callback is not None:
                callback(str(info["name"]))

            ready_callback = None
            with self._lock:
                if self._stop_event.is_set():
                    return
                try:
                    self._open_stream(info)
                    ready_callback = self._on_device_ready
                except Exception:
                    LOGGER.exception("Failed to reconnect WASAPI loopback")
            if ready_callback is not None and not self._stop_event.is_set():
                ready_callback(str(info["name"]))

    # ── PyAudio callback ──────────────────────────────────────────── #

    def _callback(self, data, frame_count, time_info, status, generation: int):
        import pyaudiowpatch as pyaudio
        # Exceptions must not propagate out of a PyAudio callback — the C layer
        # would swallow them and silently stop the stream.
        try:
            with self._lock:
                if generation != self._stream_generation:
                    return None, pyaudio.paContinue
                channels = self._channels
                native_rate = self._native_rate
                on_chunk = self._on_chunk
                self._last_callback_at = time.monotonic()
            audio = np.frombuffer(data, dtype=np.float32).copy()
            if channels > 1:
                audio = audio.reshape(-1, channels).mean(axis=1)
            if native_rate != SAMPLE_RATE:
                audio = _resample(audio, native_rate, SAMPLE_RATE)
            self._log_audio_level(audio, status)
            if on_chunk is not None:
                on_chunk(audio)
        except Exception:
            with self._lock:
                self._callback_error = True
            LOGGER.exception("Error in loopback callback")
        return None, pyaudio.paContinue

    def _reconnect_reason(self, info: dict) -> str | None:
        if info["index"] != self._device_index:
            return "default output changed"
        self._log_stale_stream_state()
        return None

    def _log_stale_stream_state(self) -> None:
        reason = None
        if self._callback_error:
            reason = "callback error"
        elif self._stream is None:
            reason = "stream closed"
        else:
            try:
                if not self._stream.is_active():
                    reason = "stream inactive"
            except Exception as exc:
                reason = f"stream state unknown: {exc}"
        if reason is None:
            return
        now = time.monotonic()
        if now - self._last_stale_log < 5.0:
            return
        self._last_stale_log = now
        LOGGER.warning(
            "Current loopback is stale (%s), waiting for Windows default output to change",
            reason,
        )

    def _log_audio_level(self, audio: np.ndarray, status: int) -> None:
        if status:
            LOGGER.warning("Loopback callback status=%s", status)
        now = time.monotonic()
        if now - self._last_level_log < 3.0:
            return
        self._last_level_log = now
        if audio.size == 0:
            LOGGER.warning("LoopbackCapture received an empty audio chunk")
            return
        rms = float(np.sqrt(np.mean(audio ** 2)))
        peak = float(np.max(np.abs(audio)))
        if rms >= 0.001:
            self._saw_signal = True
            LOGGER.debug("LoopbackCapture audio level: rms=%.5f peak=%.5f", rms, peak)
        elif not self._saw_signal:
            LOGGER.info(
                "LoopbackCapture is receiving silence: device=[%s] rms=%.5f peak=%.5f",
                self._device_index,
                rms,
                peak,
            )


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


def _device_channels(info: dict) -> int:
    return max(
        1,
        int(info.get("maxInputChannels") or 0),
        int(info.get("maxOutputChannels") or 0),
    )
