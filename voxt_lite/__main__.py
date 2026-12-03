"""voxt-lite                 run the tray app
voxt-lite transcribe FILE  print the transcript of an audio or video file (uses your [asr] settings)
"""

from __future__ import annotations

import ctypes
import logging
import sys

from . import config


def _setup_logging() -> None:
    config.APP_DIR.mkdir(parents=True, exist_ok=True)
    handlers: list[logging.Handler] = [logging.FileHandler(config.LOG_PATH, encoding="utf-8")]
    if sys.stderr is not None:  # None under pythonw
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s", handlers=handlers)


def _single_instance() -> bool:
    kernel32 = ctypes.windll.kernel32
    _single_instance.handle = kernel32.CreateMutexW(None, False, "Local\\VoxtLiteSingleInstance")
    return kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS


def main() -> None:
    _setup_logging()
    args = sys.argv[1:]
    if args[:1] == ["transcribe"] and len(args) == 2:
        from . import asr

        cfg = config.load()
        terms = [t for t in cfg["dictionary"]["terms"] if str(t).strip()]
        engine = asr.make(cfg["asr"])
        print(engine.transcribe(args[1], terms))
        logging.info("transcribed on %s", engine.device)
        return
    if args:
        print(__doc__)
        sys.exit(2)

    if not _single_instance():
        print("Voxt Lite is already running (see the tray).")
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    from .app import App

    App().run()


if __name__ == "__main__":
    main()
