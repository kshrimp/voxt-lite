"""Reading the selection and typing results into the focused app, via the clipboard."""

from __future__ import annotations

import ctypes
import threading
import time

import pyperclip
from pynput.keyboard import Controller, Key

# Set while we send keystrokes, so the hotkey listener ignores our own Ctrl+C / Ctrl+V.
INJECTING = threading.Event()
_kb = Controller()
_user32 = ctypes.windll.user32 if hasattr(ctypes, "windll") else None


def foreground_window() -> int:
    return _user32.GetForegroundWindow() if _user32 else 0


def focus_window(hwnd: int) -> None:
    if _user32 and hwnd:
        _user32.SetForegroundWindow(hwnd)
        time.sleep(0.08)


def _ctrl(key: str) -> None:
    INJECTING.set()
    try:
        with _kb.pressed(Key.ctrl):
            _kb.press(key)
            _kb.release(key)
    finally:
        time.sleep(0.03)
        INJECTING.clear()


def _safe_paste() -> str:
    try:
        return pyperclip.paste() or ""
    except Exception:
        return ""


def get_selection(timeout: float = 0.35) -> str:
    """Copy the current selection and give the clipboard back. Returns "" if nothing is selected."""
    before = _safe_paste()
    pyperclip.copy("")
    _ctrl("c")
    deadline = time.time() + timeout
    text = ""
    while time.time() < deadline:
        text = _safe_paste()
        if text:
            break
        time.sleep(0.02)
    pyperclip.copy(before)
    return text


def insert_text(text: str, restore: bool = True) -> None:
    before = _safe_paste() if restore else None
    pyperclip.copy(text)
    time.sleep(0.04)
    _ctrl("v")
    if restore:
        # Give the target app time to read the clipboard before restoring it.
        def put_back() -> None:
            time.sleep(0.6)
            if _safe_paste() == text:
                pyperclip.copy(before or "")

        threading.Thread(target=put_back, daemon=True).start()


def copy_text(text: str) -> None:
    pyperclip.copy(text)
