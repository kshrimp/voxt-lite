"""System tray icon and menu."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pystray
from PIL import Image, ImageDraw

from . import config

if TYPE_CHECKING:
    from .app import App


def _icon_image() -> Image.Image:
    s = 64
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((2, 2, s - 2, s - 2), fill=(79, 140, 255, 255))
    # a simple microphone
    d.rounded_rectangle((24, 12, 40, 38), radius=8, fill="white")
    d.arc((17, 22, 47, 46), start=0, end=180, fill="white", width=4)
    d.line((32, 46, 32, 53), fill="white", width=4)
    d.line((24, 53, 40, 53), fill="white", width=4)
    return img


class Tray:
    def __init__(self, app: "App") -> None:
        self.app = app
        self.icon = pystray.Icon(
            "voxt-lite",
            _icon_image(),
            "Voxt Lite",
            menu=pystray.Menu(
                pystray.MenuItem(lambda _: self.app.status(), None, enabled=False),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Open settings", lambda: self.app.open_path(config.CONFIG_PATH)),
                pystray.MenuItem("Reload settings", self._reload),
                pystray.MenuItem("Open history", lambda: self.app.open_path(config.HISTORY_PATH)),
                pystray.MenuItem("Open log", lambda: self.app.open_path(config.LOG_PATH)),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Quit", lambda: self.app.quit()),
            ),
        )

    def _reload(self) -> None:
        try:
            self.app.reload()
            self.app.ui.call(self.app.ui.flash, "Settings reloaded")
            import threading

            threading.Thread(target=self.app._warm_up, daemon=True).start()
        except Exception as e:
            self.app._fail(e)

    def start(self) -> None:
        self.icon.run_detached()

    def refresh(self) -> None:
        self.icon.update_menu()

    def stop(self) -> None:
        self.icon.stop()
