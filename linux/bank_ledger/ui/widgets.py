"""Input widgets that Tk cannot provide for Persian text."""

import tkinter as tk
from tkinter.font import nametofont

from ..text import wrap_logical_text
from .native_text import display_text
from .theme import ACCENT, BG, FIELD, MUTED, SELECT, TEXT


class PersianEntry(tk.Frame):
    """A single-line input for Persian text.

    Tk's Entry draws logical text left to right, so on X11 typed Persian comes out reversed and unjoined.
    This keeps the typed text in logical order and shows it through display_text(), which shapes it only
    where the platform does not do so itself.
    """

    def __init__(self, parent, width=28):
        super().__init__(parent, bg=FIELD, highlightthickness=2, highlightbackground=SELECT, highlightcolor=ACCENT)
        self.buffer = ""
        self.focused = False
        self.label = tk.Label(self, bg=FIELD, fg=TEXT, anchor="e", justify="right", width=width)
        self.label.pack(fill="x", padx=6, pady=6)
        self.bind("<Key>", self._on_key)
        self.bind("<FocusIn>", self._on_focus)
        self.bind("<FocusOut>", self._on_focus)
        self.label.bind("<Button-1>", lambda _event: self.focus_set())
        self.render()

    def get(self):
        return self.buffer

    def set_text(self, text):
        self.buffer = text
        self.render()

    def render(self):
        caret = "|" if self.focused else ""
        self.label.config(text=display_text(self.buffer + caret))

    def _on_focus(self, event):
        self.focused = event.type == tk.EventType.FocusIn
        self.render()

    def _on_key(self, event):
        if event.keysym == "BackSpace":
            self.buffer = self.buffer[:-1]
        elif event.state & 0x4 and event.keysym.lower() == "v":
            try:
                self.buffer += self.clipboard_get().replace("\n", " ")
            except tk.TclError:
                return
        elif event.char and event.char.isprintable():
            self.buffer += event.char
        else:
            return
        self.render()


class WrappedPersianLabel(tk.Label):
    """Wrap in reading order, then place each finished line right-aligned."""

    def __init__(self, parent, text):
        super().__init__(parent, bg=BG, fg=MUTED, anchor="e", justify="right", padx=4, font="TkDefaultFont")
        self.logical_text = text
        self.text_font = nametofont("TkDefaultFont", self)
        self.bind("<Configure>", self._reflow)

    def _reflow(self, event):
        width = event.width - 2 * int(self.cget("padx"))
        if width > 0:
            lines = wrap_logical_text(self.logical_text, width, self.text_font.measure, display_text)
            if lines != self.cget("text"):
                self.configure(text=lines)
