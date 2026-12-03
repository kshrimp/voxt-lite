"""Microphone capture at 16 kHz mono, plus short sound cues."""

from __future__ import annotations

import io
import threading
import wave

import numpy as np
import sounddevice as sd

RATE = 16000


class Recorder:
    def __init__(self) -> None:
        self._chunks: list[np.ndarray] = []
        self._stream: sd.InputStream | None = None
        self._rate = RATE
        self.level = 0.0

    def _callback(self, indata, frames, time_info, status) -> None:
        mono = indata[:, 0].copy()
        self._chunks.append(mono)
        rms = float(np.sqrt(np.mean(mono * mono))) if len(mono) else 0.0
        self.level = 0.7 * self.level + 0.3 * min(1.0, rms * 12)

    def start(self) -> None:
        self._chunks = []
        self.level = 0.0
        try:
            self._rate = RATE
            self._stream = sd.InputStream(samplerate=RATE, channels=1, dtype="float32", callback=self._callback)
        except Exception:
            # Some devices refuse 16 kHz; record at their own rate and resample on stop.
            self._rate = int(sd.query_devices(kind="input")["default_samplerate"])
            self._stream = sd.InputStream(samplerate=self._rate, channels=1, dtype="float32", callback=self._callback)
        self._stream.start()

    def stop(self) -> np.ndarray:
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None
        audio = np.concatenate(self._chunks) if self._chunks else np.zeros(0, dtype=np.float32)
        self._chunks = []
        if self._rate != RATE and len(audio):
            n = int(len(audio) * RATE / self._rate)
            audio = np.interp(np.linspace(0, len(audio) - 1, n), np.arange(len(audio)), audio).astype(np.float32)
        return audio


def to_wav_bytes(audio: np.ndarray) -> bytes:
    pcm = (np.clip(audio, -1, 1) * 32767).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


def cue(kind: str) -> None:
    """Non-blocking beep: start, stop, cancel, error."""
    tones = {"start": [(880, 70)], "stop": [(660, 70)], "cancel": [(440, 90)], "error": [(300, 120), (300, 120)]}

    def play() -> None:
        try:
            import winsound

            for freq, ms in tones.get(kind, []):
                winsound.Beep(freq, ms)
        except Exception:
            pass

    threading.Thread(target=play, daemon=True).start()


def prepare(audio: np.ndarray) -> tuple[np.ndarray, float]:
    """Trim the start cue, level a quiet laptop mic, and measure how much of it is voice.

    Returns the audio and the seconds of 30 ms frames clearly louder than the background.
    """
    audio = audio[int(0.15 * RATE):]  # the start beep is picked up by the mic
    audio = audio - float(np.mean(audio)) if len(audio) else audio
    frame = int(0.03 * RATE)
    n = len(audio) // frame
    if n == 0:
        return audio, 0.0
    rms = np.sqrt(np.mean(audio[: n * frame].reshape(n, frame) ** 2, axis=1))
    floor = max(float(np.percentile(rms, 20)), 1e-4)
    voiced = rms > max(floor * 2.5, 0.003)
    peak = float(np.max(np.abs(audio)))
    if 0 < peak < 0.5:
        audio = audio * min(0.5 / peak, 10.0)
    return audio.astype(np.float32), float(voiced.sum()) * 0.03


def save_wav(audio: np.ndarray, path) -> None:
    with open(path, "wb") as f:
        f.write(to_wav_bytes(audio))
