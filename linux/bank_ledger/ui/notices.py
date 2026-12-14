"""Message boxes: the app passes logical text and this prepares it for the platform's own dialog."""

from tkinter import messagebox

from .native_text import dialog_body, dialog_caption


def _show(display, title, message, parent, **options):
    if parent is not None:
        options["parent"] = parent
    return display(dialog_caption(title), dialog_body(message), **options)


def showinfo(title, message, *, parent=None):
    return _show(messagebox.showinfo, title, message, parent)


def showerror(title, message, *, parent=None):
    return _show(messagebox.showerror, title, message, parent)


def showwarning(title, message, *, parent=None):
    return _show(messagebox.showwarning, title, message, parent)


def askyesno(title, message, *, parent=None):
    return _show(messagebox.askyesno, title, message, parent, default=messagebox.NO)
