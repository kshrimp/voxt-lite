"""Tk windows: the status pill at the bottom of the screen and the Rewrite answer card.

Tk must only be touched from the main thread; other threads go through UI.call().
"""

from __future__ import annotations

import queue
import time
import tkinter as tk
from typing import Callable

BG = "#17181c"
FG = "#f2f2f3"
MUTED = "#9a9ba3"
ACCENT = "#4f8cff"
RED = "#ff5d5d"
FONT = ("Segoe UI", 10)


class UI:
    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.withdraw()
        self._q: queue.Queue = queue.Queue()
        self.level: Callable[[], float] = lambda: 0.0
        self._build_pill()
        self._card: tk.Toplevel | None = None
        self._hide_job = None
        self._rec_started: float | None = None
        self.root.after(30, self._pump)

    # ---- threading ----
    def call(self, fn: Callable, *args) -> None:
        self._q.put((fn, args))

    def _pump(self) -> None:
        try:
            while True:
                fn, args = self._q.get_nowait()
                fn(*args)
        except queue.Empty:
            pass
        if self._rec_started is not None:
            self._tick()
        self.root.after(30, self._pump)

    def run(self) -> None:
        self.root.mainloop()

    def quit(self) -> None:
        self.root.quit()

    # ---- status pill ----
    def _build_pill(self) -> None:
        p = self.pill = tk.Toplevel(self.root, bg=BG)
        p.overrideredirect(True)
        p.attributes("-topmost", True)
        p.attributes("-alpha", 0.94)
        p.withdraw()
        frame = tk.Frame(p, bg=BG, padx=14, pady=8)
        frame.pack()
        self.dot = tk.Canvas(frame, width=10, height=10, bg=BG, highlightthickness=0)
        self.dot.pack(side="left", padx=(0, 8))
        self.dot_id = self.dot.create_oval(1, 1, 9, 9, fill=ACCENT, outline="")
        self.label = tk.Label(frame, text="", bg=BG, fg=FG, font=FONT)
        self.label.pack(side="left")
        self.meter = tk.Canvas(frame, width=60, height=10, bg=BG, highlightthickness=0)
        self.meter_bar = self.meter.create_rectangle(0, 2, 0, 8, fill=RED, outline="")

    def _place_pill(self) -> None:
        p = self.pill
        p.update_idletasks()
        w, h = p.winfo_reqwidth(), p.winfo_reqheight()
        sw, sh = p.winfo_screenwidth(), p.winfo_screenheight()
        p.geometry(f"+{(sw - w) // 2}+{sh - h - 90}")

    def _show(self, text: str, color: str, meter: bool) -> None:
        if self._hide_job:
            self.root.after_cancel(self._hide_job)
            self._hide_job = None
        self.label.config(text=text)
        self.dot.itemconfig(self.dot_id, fill=color)
        if meter:
            self.meter.pack(side="left", padx=(10, 0))
        else:
            self.meter.pack_forget()
        self.pill.deiconify()
        self._place_pill()
        self.pill.lift()

    def recording(self, mode_label: str) -> None:
        self._mode_label = mode_label
        self._rec_started = time.time()
        self._show(f"{mode_label}  0:00", RED, meter=True)

    def _tick(self) -> None:
        secs = int(time.time() - self._rec_started)
        self.label.config(text=f"{self._mode_label}  {secs // 60}:{secs % 60:02d}")
        self.meter.coords(self.meter_bar, 0, 2, max(2, 60 * self.level()), 8)

    def busy(self, text: str) -> None:
        self._rec_started = None
        self._show(text, ACCENT, meter=False)

    def flash(self, text: str, error: bool = False, ms: int = 2200) -> None:
        self._rec_started = None
        self._show(text, RED if error else MUTED, meter=False)
        self._hide_job = self.root.after(ms, self.hide)

    def hide(self) -> None:
        self._rec_started = None
        self._hide_job = None
        self.pill.withdraw()

    # ---- Rewrite card ----
    def card(self, title: str, text: str, on_insert: Callable[[str], None], on_copy: Callable[[str], None]) -> None:
        self.hide()
        if self._card is not None:
            self._card.destroy()
        c = self._card = tk.Toplevel(self.root, bg=BG)
        c.title(title)
        c.attributes("-topmost", True)
        c.minsize(380, 200)
        body = tk.Text(c, wrap="word", bg="#202127", fg=FG, insertbackground=FG, relief="flat",
                       font=("Segoe UI", 11), padx=12, pady=10, height=14, width=60)
        body.insert("1.0", text)
        body.pack(fill="both", expand=True, padx=10, pady=(10, 6))
        bar = tk.Frame(c, bg=BG)
        bar.pack(fill="x", padx=10, pady=(0, 10))

        def current() -> str:
            return body.get("1.0", "end-1c")

        def close(*_):
            c.destroy()
            self._card = None

        def insert(*_):
            t = current()
            close()
            on_insert(t)

        def copy(*_):
            on_copy(current())
            close()

        def button(label, cmd, primary=False):
            return tk.Button(bar, text=label, command=cmd, relief="flat", padx=14, pady=4, font=FONT,
                             bg=ACCENT if primary else "#2b2c33", fg=FG, activebackground="#3a3b44",
                             activeforeground=FG, bd=0, cursor="hand2")

        button("Close", close).pack(side="right")
        button("Copy", copy).pack(side="right", padx=6)
        button("Insert", insert, primary=True).pack(side="right")
        tk.Label(bar, text="Ctrl+Enter inserts · Esc closes", bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(side="left")
        c.bind("<Control-Return>", insert)
        c.bind("<Escape>", close)
        c.protocol("WM_DELETE_WINDOW", close)
        c.update_idletasks()
        w, h = c.winfo_reqwidth(), c.winfo_reqheight()
        c.geometry(f"+{(c.winfo_screenwidth() - w) // 2}+{(c.winfo_screenheight() - h) // 3}")
        c.lift()
        c.focus_force()
        body.focus_set()
