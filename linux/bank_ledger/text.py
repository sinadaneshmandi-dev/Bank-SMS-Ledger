"""Persian text: digits and letters are normalized for matching, and shaped so that Tk and reportlab can draw them."""

import arabic_reshaper
from bidi.algorithm import get_display

_DIGIT_MAP = {
    **{0x6F0 + i: str(i) for i in range(10)},
    **{0x660 + i: str(i) for i in range(10)},
}
_LETTER_MAP = str.maketrans({0x064A: "\u06cc", 0x0643: "\u06a9"})


def normalize_digits(text):
    """Converts Persian and Arabic-Indic digits to ASCII digits."""
    return text.translate(_DIGIT_MAP)


def normalize_text(text):
    """Normalizes Persian and Arabic letter variants and zero-width joiners, for matching."""
    return normalize_digits(text).translate(_LETTER_MAP).replace("\u200c", " ")


def to_amount(text):
    """Keeps only the digits, so '1,250,000' becomes 1250000. Returns None when there are none."""
    digits = "".join(ch for ch in normalize_digits(text) if ch.isdigit())
    return int(digits) if digits else None


def shape(text):
    """Joins Persian letters and reorders the line right to left, for display."""
    return get_display(arabic_reshaper.reshape(str(text)))


def wrap_logical_text(text, max_width, measure, display):
    """Wrap in reading order, then hand each finished line to display() for drawing."""
    lines = []
    for paragraph in text.split("\n"):
        line = ""
        for word in paragraph.split():
            candidate = f"{line} {word}" if line else word
            if line and measure(display(candidate)) > max_width:
                lines.append(display(line))
                line = word
            else:
                line = candidate
        lines.append(display(line))
    return "\n".join(lines)
