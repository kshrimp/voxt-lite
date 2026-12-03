"""Speech recognition: faster-whisper on this PC, or an OpenAI-compatible API."""

from __future__ import annotations

import gc
import importlib.util
import logging
import os
import threading
import time
from pathlib import Path

import numpy as np

from . import config
from .audio import to_wav_bytes

log = logging.getLogger(__name__)


def _add_cuda_dll_dirs() -> None:
    """Make the pip-installed CUDA 12 / cuDNN 9 DLLs (the `cuda` extra) findable on Windows."""
    spec = importlib.util.find_spec("nvidia")
    if not spec or not spec.submodule_search_locations:
        return
    for root in spec.submodule_search_locations:
        for sub in ("cublas", "cudnn", "cuda_runtime", "cuda_nvrtc"):
            bin_dir = Path(root) / sub / "bin"
            if bin_dir.is_dir():
                os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ.get("PATH", "")
                if hasattr(os, "add_dll_directory"):
                    os.add_dll_directory(str(bin_dir))


_STOCK = {
    "thank you", "thank you very much", "thanks for watching", "thank you for watching", "thanks",
    "you", "bye", "bye bye", "okay", "so", "subtitles by the amara.org community", "please subscribe",
}


def _is_stock_phrase(text: str) -> bool:
    return text.lower().strip(" .!?,。！？") in _STOCK


def _looks_like_cuda_error(e: Exception) -> bool:
    msg = str(e).lower()
    return any(s in msg for s in ("cuda", "cublas", "cudnn", "dll", "gpu"))


class LocalWhisper:
    def __init__(self, cfg: dict) -> None:
        self.cfg = cfg
        self._model = None
        self._device = None
        self._lock = threading.Lock()
        self._timer: threading.Timer | None = None

    @property
    def device(self) -> str | None:
        return self._device

    def _load(self, force_cpu: bool = False) -> None:
        from faster_whisper import WhisperModel

        _add_cuda_dll_dirs()
        want = "cpu" if force_cpu else self.cfg["device"]
        if want == "auto":
            try:
                import ctranslate2

                want = "cuda" if ctranslate2.get_cuda_device_count() > 0 else "cpu"
            except Exception:
                want = "cpu"
        compute = self.cfg["compute_type"]
        if compute == "auto":
            compute = "float16" if want == "cuda" else "int8"
        log.info("loading whisper %s on %s (%s)", self.cfg["model"], want, compute)
        t0 = time.time()
        try:
            self._model = WhisperModel(self.cfg["model"], device=want, compute_type=compute)
            self._device = want
        except Exception as e:
            if want == "cuda":
                log.warning("GPU load failed (%s); using the CPU", e)
                self._model = WhisperModel(self.cfg["model"], device="cpu", compute_type="int8")
                self._device = "cpu"
            else:
                raise
        log.info("speech model ready on %s in %.1fs", self._device, time.time() - t0)

    def warm_up(self) -> None:
        with self._lock:
            if self._model is None:
                self._load()
        self._schedule_unload()

    def _run(self, audio, terms: list[str]) -> str:
        segments, info = self._model.transcribe(
            audio,
            language=self.cfg["language"] or None,
            beam_size=5,
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 500, "speech_pad_ms": 300},
            initial_prompt=(", ".join(terms) + ".") if terms else None,
            condition_on_previous_text=False,
            no_speech_threshold=0.5,
        )
        kept = []
        for s in segments:
            text = s.text.strip()
            # Whisper invents text on silence and noise ("Thank you.", "Thanks for watching!").
            if s.no_speech_prob > 0.5 and s.avg_logprob < -0.7:
                log.info("dropped likely non-speech segment %r (no_speech %.2f, logprob %.2f)", text, s.no_speech_prob, s.avg_logprob)
                continue
            if _is_stock_phrase(text) and s.no_speech_prob > 0.2:
                log.info("dropped stock phrase %r (no_speech %.2f)", text, s.no_speech_prob)
                continue
            if s.compression_ratio > 2.4:
                log.info("dropped repetitive segment %r", text)
                continue
            kept.append(s.text)
        log.info("language %s (%.2f)", info.language, info.language_probability)
        return "".join(kept).strip()

    def transcribe(self, audio: np.ndarray | str, terms: list[str]) -> str:
        with self._lock:
            if self._model is None:
                self._load()
            try:
                text = self._run(audio, terms)
            except Exception as e:
                # Missing cuBLAS/cuDNN usually only shows up on the first decode.
                if self._device != "cuda" or not _looks_like_cuda_error(e):
                    raise
                log.warning("GPU decode failed (%s); retrying on the CPU", e)
                self._model = None
                gc.collect()
                self._load(force_cpu=True)
                text = self._run(audio, terms)
        self._schedule_unload()
        return text

    def _schedule_unload(self) -> None:
        if self._timer:
            self._timer.cancel()
        minutes = float(self.cfg.get("unload_after_minutes") or 0)
        if minutes > 0:
            self._timer = threading.Timer(minutes * 60, self.unload)
            self._timer.daemon = True
            self._timer.start()

    def unload(self) -> None:
        with self._lock:
            if self._model is not None:
                log.info("unloading idle speech model")
                self._model = None
                gc.collect()


class ApiASR:
    device = "api"

    def __init__(self, cfg: dict) -> None:
        from openai import OpenAI

        self.cfg = cfg
        self.client = OpenAI(base_url=cfg["api_base_url"], api_key=config.api_key(cfg) or "none", timeout=120)

    def warm_up(self) -> None:
        pass

    def unload(self) -> None:
        pass

    def transcribe(self, audio: np.ndarray | str, terms: list[str]) -> str:
        if isinstance(audio, str):
            data, name = Path(audio).read_bytes(), Path(audio).name
        else:
            data, name = to_wav_bytes(audio), "speech.wav"
        kwargs = {}
        if self.cfg["language"]:
            kwargs["language"] = self.cfg["language"]
        if terms:
            kwargs["prompt"] = ", ".join(terms)
        r = self.client.audio.transcriptions.create(model=self.cfg["api_model"], file=(name, data), **kwargs)
        return (r.text if hasattr(r, "text") else str(r)).strip()


def make(cfg: dict):
    return ApiASR(cfg) if cfg["backend"] == "api" else LocalWhisper(cfg)
