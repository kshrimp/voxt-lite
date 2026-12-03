"""The controller: hotkey -> record -> recognise -> (polish | translate | rewrite) -> insert."""

from __future__ import annotations

import json
import logging
import os
import queue
import threading
import time
from datetime import datetime

from . import asr, audio, config, textio
from .hotkeys import TapTrigger
from .llm import LLM
from .tray import Tray
from .ui import UI

log = logging.getLogger(__name__)

LABELS = {"transcribe": "Listening", "translate": "Translate", "rewrite": "Rewrite"}
MIN_SECONDS = 0.35


class App:
    def __init__(self) -> None:
        self.ui = UI()
        self.recorder = audio.Recorder()
        self.ui.level = lambda: self.recorder.level
        self.state = "idle"  # idle | recording | processing
        self.mode = "transcribe"
        self.selection = ""
        self.target_hwnd = 0
        self.events: queue.Queue = queue.Queue()
        self.trigger: TapTrigger | None = None
        self.tray = Tray(self)
        self.reload()

    # ---- settings ----
    def reload(self) -> None:
        old = getattr(self, "asr", None)
        if old is not None:
            old.unload()
        self.cfg = config.load()
        self.asr = asr.make(self.cfg["asr"])
        self.llm = LLM(self.cfg["llm"])
        self.terms = [t for t in self.cfg["dictionary"]["terms"] if str(t).strip()]
        if self.trigger:
            self.trigger.stop()
        self.trigger = TapTrigger(
            self.cfg["hotkeys"]["trigger"],
            on_tap=lambda mode: self.events.put(("tap", mode)),
            on_escape=lambda: self.events.put(("esc", None)),
        )
        self.trigger.start()
        log.info("settings loaded from %s", config.CONFIG_PATH)

    def status(self) -> str:
        dev = self.asr.device or "not loaded"
        llm = self.cfg["llm"]["model"] if self.llm.enabled else "off"
        return f"Speech: {self.cfg['asr']['model'] if self.cfg['asr']['backend'] == 'local' else self.cfg['asr']['api_model']} ({dev}) · LLM: {llm}"

    # ---- event loop (its own thread: the hotkey callbacks must never block) ----
    def _events_loop(self) -> None:
        while True:
            kind, arg = self.events.get()
            try:
                if kind == "tap":
                    self._on_tap(arg)
                elif kind == "esc":
                    self._on_escape()
            except Exception as e:
                log.exception("event failed")
                self._fail(e)

    def _on_tap(self, mode: str) -> None:
        if self.state == "recording":
            self._finish()
        elif self.state == "idle":
            self._begin(mode)

    def _on_escape(self) -> None:
        if self.state == "recording":
            self.recorder.stop()
            self.state = "idle"
            self._cue("cancel")
            self.ui.call(self.ui.flash, "Cancelled")

    def _begin(self, mode: str) -> None:
        if mode in ("translate", "rewrite") and not self.llm.enabled:
            self._cue("error")
            self.ui.call(self.ui.flash, f"{mode.title()} needs a language model: set [llm] enabled = true", True, 4000)
            return
        self.mode = mode
        self.target_hwnd = textio.foreground_window()
        self.selection = ""
        if mode in ("translate", "rewrite"):
            self.trigger.wait_modifiers_released()
            self.selection = textio.get_selection().strip()
        if mode == "translate" and self.selection:
            self.state = "processing"
            threading.Thread(target=self._process, args=(None,), daemon=True).start()
            return
        self.recorder.start()
        log.info("recording: %s%s", mode, " (with selection)" if self.selection else "")
        self.state = "recording"
        self._cue("start")
        label = LABELS[mode] + (" · with selection" if self.selection else "")
        self.ui.call(self.ui.recording, label)

    def _finish(self) -> None:
        pcm = self.recorder.stop()
        self._cue("stop")
        if len(pcm) < audio.RATE * MIN_SECONDS:
            self.state = "idle"
            self.ui.call(self.ui.flash, "Too short")
            return
        self.state = "processing"
        threading.Thread(target=self._process, args=(pcm,), daemon=True).start()

    # ---- the work ----
    def _process(self, pcm) -> None:
        try:
            raw = ""
            if pcm is not None:
                self.ui.call(self.ui.busy, "Transcribing…")
                pcm, voiced = audio.prepare(pcm)
                if self.cfg["general"]["keep_last_recording"]:
                    audio.save_wav(pcm, config.APP_DIR / "last-recording.wav")
                if voiced < 0.25:
                    log.info("no voice in %.1fs of audio (voiced %.2fs)", len(pcm) / audio.RATE, voiced)
                    self.ui.call(self.ui.flash, "Heard nothing")
                    return
                t0 = time.time()
                raw = self.asr.transcribe(pcm, self.terms)
                log.info("asr %.2fs for %.1fs audio (%.1fs voiced): %r", time.time() - t0, len(pcm) / audio.RATE, voiced, raw)
                if not raw:
                    self.ui.call(self.ui.flash, "Heard nothing")
                    return

            if self.mode == "transcribe":
                result = raw
                if self.llm.enabled and self.cfg["llm"]["polish"]:
                    self.ui.call(self.ui.busy, "Polishing…")
                    try:
                        result = self.llm.polish(raw, self.terms)
                    except Exception as e:
                        log.warning("polish failed, typing the raw text: %s", e)
                        self.ui.call(self.ui.flash, "Language model failed; typed the raw text", True)
                self._insert(result)
            elif self.mode == "translate":
                self.ui.call(self.ui.busy, "Translating…")
                result = self.llm.translate(self.selection or raw, self.cfg["translate"]["target_language"], self.terms)
                self._insert(result)
            else:
                self.ui.call(self.ui.busy, "Thinking…")
                result = self.llm.rewrite(raw, self.selection)
                self.ui.call(self.ui.card, f"Rewrite · {raw[:60]}", result, self._insert_from_card, textio.copy_text)

            self._history(raw, result)
        except Exception as e:
            log.exception("processing failed")
            self._fail(e)
        finally:
            self.state = "idle"

    def _insert(self, text: str) -> None:
        log.info("inserting %d characters", len(text))
        if textio.foreground_window() != self.target_hwnd:
            textio.focus_window(self.target_hwnd)
        textio.insert_text(text, restore=self.cfg["general"]["restore_clipboard"])
        self.ui.call(self.ui.hide)

    def _insert_from_card(self, text: str) -> None:
        # Called on the Tk thread after the card closes; type into the app that was in front before.
        def go() -> None:
            textio.focus_window(self.target_hwnd)
            time.sleep(0.1)
            textio.insert_text(text, restore=self.cfg["general"]["restore_clipboard"])

        threading.Thread(target=go, daemon=True).start()

    def _history(self, raw: str, result: str) -> None:
        if not self.cfg["general"]["save_history"]:
            return
        row = {"time": datetime.now().isoformat(timespec="seconds"), "mode": self.mode, "heard": raw,
               "selection": self.selection, "result": result}
        with config.HISTORY_PATH.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    def _fail(self, e: Exception) -> None:
        self._cue("error")
        msg = str(e).splitlines()[0][:110] if str(e) else type(e).__name__
        self.ui.call(self.ui.flash, f"Error: {msg}", True, 5000)

    def _cue(self, kind: str) -> None:
        if self.cfg["general"]["sounds"]:
            audio.cue(kind)

    # ---- lifecycle ----
    def run(self) -> None:
        threading.Thread(target=self._events_loop, daemon=True).start()
        threading.Thread(target=self._warm_up, daemon=True).start()
        self.tray.start()
        key = self.cfg["hotkeys"]["trigger"]
        self.ui.call(self.ui.flash, f"Voxt Lite is ready · tap {key} to talk", False, 3500)
        self.ui.run()

    def _warm_up(self) -> None:
        try:
            self.ui.call(self.ui.busy, "Loading speech model…")
            self.asr.warm_up()
            self.ui.call(self.ui.flash, f"Ready · {self.status()}", False, 3500)
            self.tray.refresh()
        except Exception as e:
            log.exception("warm-up failed")
            self._fail(e)

    def quit(self) -> None:
        if self.trigger:
            self.trigger.stop()
        self.tray.stop()
        self.ui.call(self.ui.quit)

    def open_path(self, path) -> None:
        if not path.exists():
            path.touch()
        os.startfile(path)  # noqa: S606 (Windows only)
