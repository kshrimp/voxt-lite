"""A global "tap the key on its own" trigger, with Shift / Alt choosing the mode, and Esc."""

from __future__ import annotations

import logging
import time
from typing import Callable

from pynput import keyboard
from pynput.keyboard import Key

from .textio import INJECTING

log = logging.getLogger(__name__)

SHIFTS = {Key.shift, Key.shift_l, Key.shift_r}
ALTS = {Key.alt, Key.alt_l, Key.alt_r, Key.alt_gr}
CTRLS = {Key.ctrl, Key.ctrl_l, Key.ctrl_r}
MODIFIERS = SHIFTS | ALTS | CTRLS | {Key.cmd, Key.cmd_l, Key.cmd_r}


def parse_key(name: str):
    name = name.strip().lower()
    if hasattr(Key, name):
        return getattr(Key, name)
    if len(name) == 1:
        return keyboard.KeyCode.from_char(name)
    raise ValueError(f"unknown key {name!r}; use a pynput Key name such as ctrl_r, alt_r or f9")


class TapTrigger:
    """Calls on_tap(mode) when the trigger key is pressed and released with no other key in between.

    mode is "translate" if Shift was held, "rewrite" if Alt was held, otherwise "transcribe".
    """

    def __init__(self, trigger: str, on_tap: Callable[[str], None], on_escape: Callable[[], None]) -> None:
        self.trigger = parse_key(trigger)
        self.on_tap = on_tap
        self.on_escape = on_escape
        self.pressed: set = set()
        self._down = False
        self._spoiled = False
        self._mode = "transcribe"
        self._listener = keyboard.Listener(on_press=self._press, on_release=self._release)

    def start(self) -> None:
        self._listener.start()

    def stop(self) -> None:
        self._listener.stop()

    def _canon(self, key):
        return self._listener.canonical(key) if isinstance(key, keyboard.KeyCode) else key

    def _press(self, key) -> None:
        if INJECTING.is_set():
            return
        if key == self.trigger:
            if not self._down:  # ignore auto-repeat
                self._down = True
                held = self.pressed
                self._spoiled = bool(held - MODIFIERS)
                self._mode = "translate" if held & SHIFTS else "rewrite" if held & ALTS else "transcribe"
            return
        self.pressed.add(self._canon(key))
        if self._down:
            if key in SHIFTS:
                self._mode = "translate"
            elif key in ALTS:
                self._mode = "rewrite"
            else:
                self._spoiled = True  # a shortcut such as Ctrl+C, not a tap
        if key == Key.esc:
            self.on_escape()

    def _release(self, key) -> None:
        if INJECTING.is_set():
            return
        if key == self.trigger:
            if self._down and not self._spoiled:
                self.on_tap(self._mode)
            self._down = False
            return
        self.pressed.discard(self._canon(key))

    def wait_modifiers_released(self, timeout: float = 1.5) -> None:
        """So that a Ctrl+C we send is not seen as Shift+Ctrl+C."""
        deadline = time.time() + timeout
        while self.pressed & MODIFIERS and time.time() < deadline:
            time.sleep(0.02)
