"""Settings live in %APPDATA%\\VoxtLite\\config.toml, written with defaults on first run."""

from __future__ import annotations

import copy
import os
import tomllib
from pathlib import Path

APP_DIR = Path(os.environ.get("APPDATA", Path.home())) / "VoxtLite"
CONFIG_PATH = APP_DIR / "config.toml"
HISTORY_PATH = APP_DIR / "history.jsonl"
LOG_PATH = APP_DIR / "voxt-lite.log"

DEFAULT_TOML = """\
# Voxt Lite settings. Choose "Reload settings" in the tray menu after editing.

[hotkeys]
# Tap this key on its own to start, and tap it again to stop. Esc cancels.
#   alone        -> Transcribe (type what you said)
#   with Shift   -> Translate (the selected text, or what you say)
#   with Alt     -> Rewrite (say what to do with the selected text; the answer opens in a card)
# Any pynput key name works: ctrl_r, alt_r, f9, f13, scroll_lock, pause, ...
trigger = "ctrl_r"

[asr]
# "local" runs faster-whisper on this PC. "api" sends the recording to an
# OpenAI-compatible /audio/transcriptions endpoint (OpenAI, Groq, a local server, ...).
backend = "local"
# tiny, base, small, medium, large-v3, large-v3-turbo, distil-large-v3
model = "large-v3-turbo"
device = "auto"          # auto, cuda, cpu
compute_type = "auto"    # auto = float16 on GPU, int8 on CPU
language = ""            # "" detects the language each time; set "en", "zh", "ja", ... if you speak one (more accurate)
unload_after_minutes = 10

api_base_url = "https://api.openai.com/v1"
api_key_env = "OPENAI_API_KEY"   # read the key from this environment variable...
api_key = ""                     # ...or put it here
api_model = "gpt-4o-transcribe"

[llm]
# Any OpenAI-compatible chat API. Translate and Rewrite need it; Transcribe can use it to polish.
enabled = false
base_url = "http://localhost:11434/v1"   # Ollama. Or https://api.deepseek.com/v1, https://api.openai.com/v1, ...
api_key_env = ""
api_key = "ollama"
model = "qwen3:8b"
polish = true            # remove fillers and false starts, fix punctuation
timeout_seconds = 60

[translate]
target_language = "English"

[dictionary]
# Names and jargon: they guide the speech model and the polish step.
terms = []

[general]
sounds = true
save_history = true
restore_clipboard = true
# Keep the most recent recording as last-recording.wav next to this file, to check what the mic heard.
keep_last_recording = true
"""

_DEFAULTS = tomllib.loads(DEFAULT_TOML)


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load() -> dict:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    if not CONFIG_PATH.exists():
        CONFIG_PATH.write_text(DEFAULT_TOML, encoding="utf-8")
    with CONFIG_PATH.open("rb") as f:
        return _merge(_DEFAULTS, tomllib.load(f))


def api_key(section: dict) -> str:
    env = section.get("api_key_env") or ""
    return (os.environ.get(env, "") if env else "") or section.get("api_key") or ""
