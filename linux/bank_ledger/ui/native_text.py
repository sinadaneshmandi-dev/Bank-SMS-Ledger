"""How much of the text work each platform needs before it draws Persian text.

Windows reorders and joins right-to-left text itself, so it must be given logical text. Tk on X11 does not,
so it gets text already shaped into visual order. PDFs are drawn by reportlab, which does neither.
"""

import sys
from unicodedata import bidirectional

from ..text import shape

IS_WINDOWS = sys.platform == "win32"

# MessageBoxW reads two leading marks as a request for right-to-left reading order.
_RTL_MARK = "\u200f" * 2


def display_text(text):
    """Text for a Tk-drawn widget or canvas."""
    return str(text) if IS_WINDOWS else shape(text)


def _is_rtl(text):
    return any(bidirectional(char) in ("R", "AL") for char in text)


def dialog_caption(text):
    """A message box caption, laid out by the platform's own dialog."""
    text = str(text)
    return _RTL_MARK + text if IS_WINDOWS and _is_rtl(text) else display_text(text)


def dialog_body(text):
    """A message box message: Persian lines ask for right-to-left, file paths and figures stay as they are."""
    lines = str(text).split("\n")
    if not IS_WINDOWS:
        return "\n".join(shape(line) for line in lines)
    return "\n".join(_RTL_MARK + line if _is_rtl(line) else line for line in lines)
