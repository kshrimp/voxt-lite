# Voxt Lite

A light Windows take on [Voxt](https://github.com/sgl-project/sglang-omni/tree/main/Voxt): tap a key in any app, speak, tap again, and the text appears where your cursor is. It is a small Python tray app (about 1,000 lines), not a port of Voxt's Go/Swift code.

| | Voxt 2 (macOS) | Voxt Lite (Windows) |
|---|---|---|
| Transcribe, with LLM polish | ✓ | ✓ |
| Translate (selection or speech) | ✓ | ✓ (one target language, set in config) |
| Rewrite (selection + spoken instruction, answer card) | ✓ | ✓ (card with Insert / Copy; no voice follow-ups) |
| Dictionary | ✓, with learned suggestions | list of terms in config |
| History | searchable page, Retry, export | `history.jsonl` |
| Live text while you speak, meetings, notes, app rules, updater | ✓ | – |
| Speech models | Qwen3-ASR, MOSS, Whisper, … on MLX | Whisper via faster-whisper (CUDA or CPU), or any OpenAI-compatible transcription API |
| Settings | UI | `config.toml` |

## Install

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) (it installs Python for you):
   ```powershell
   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```
2. Double-click **`run.bat`**. The first run creates the environment (with the CUDA 12 libraries for an NVIDIA GPU) and downloads the speech model, `large-v3-turbo`, about 1.6 GB.
3. Once the pill at the bottom of the screen says **Ready**, click into any text box, tap **Right Ctrl**, speak, and tap it again.

When everything works, use **`start-hidden.bat`** instead: no console, only the tray icon. To start it at login, put a shortcut to it in `shell:startup`.

No NVIDIA GPU? It falls back to the CPU automatically; set `model = "small"` or `"base"` in the config to keep it quick.

## Use

| Tap Right Ctrl… | does |
|---|---|
| alone | **Transcribe**: types what you said |
| with **Shift** held | **Translate**: the selected text right away, or what you say if nothing is selected |
| with **Alt** held | **Rewrite**: say what to do with the selected text ("shorter", "explain this"), or ask for new text. The answer opens in a card: **Insert** (Ctrl+Enter) or **Copy** |
| **Esc** while recording | cancels |

Translate and Rewrite need a language model, and Transcribe uses one to remove fillers and fix punctuation.

## Settings

Tray icon → **Open settings** edits `%APPDATA%\VoxtLite\config.toml`, and **Reload settings** applies it. The main ones:

```toml
[hotkeys]
trigger = "ctrl_r"            # or alt_r, f9, scroll_lock, pause, ...

[asr]
backend = "local"             # or "api"
model = "large-v3-turbo"      # tiny, base, small, medium, large-v3, distil-large-v3
language = ""                 # "" detects it

[llm]
enabled = true
base_url = "http://localhost:11434/v1"    # Ollama on this PC
model = "qwen3:8b"
# or a service:
# base_url = "https://api.deepseek.com/v1"
# api_key_env = "DEEPSEEK_API_KEY"
# model = "deepseek-chat"

[translate]
target_language = "English"

[dictionary]
terms = ["SGLang", "Qwen3-ASR", "Zelun"]
```

To use Qwen3-ASR like Voxt does, serve it on a machine with an OpenAI-compatible `/v1/audio/transcriptions` endpoint (for example SGLang-Omni) and set `backend = "api"`, `api_base_url` and `api_model`.

`run.bat transcribe some-file.mp3` prints a transcript of an audio or video file with your speech settings.

## Privacy

With `backend = "local"` and a language model on this PC (Ollama, LM Studio), nothing leaves the computer. With an API, the recording goes to the speech service, and the text (plus the selection, for Translate and Rewrite) goes to the language model. API keys are read from environment variables or the config file. History, settings and the log are in `%APPDATA%\VoxtLite`. Models are in the Hugging Face cache.

## Limits

- Input goes through the clipboard (Ctrl+C / Ctrl+V). The clipboard's text is restored afterwards, but images and files on it are not.
- Apps running as administrator do not accept input from a normal app; run Voxt Lite as administrator for those.
- With Right Ctrl as the trigger, a Right Ctrl tap does nothing else. Shortcuts such as Right Ctrl+C still work, because only a tap counts.
