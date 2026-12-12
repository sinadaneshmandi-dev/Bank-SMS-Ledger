"""Jalali (Persian) dates, converted to Gregorian with the same arithmetic as the Android app."""

import re

JALALI_MONTH_DAYS = [31, 31, 31, 31, 31, 31, 30, 30, 30, 30, 30, 29]
JALALI_DATE = re.compile(r"(\d{4})/(\d{1,2})/(\d{1,2})")


def jalali_to_gregorian(jy, jm, jd):
    """Converts a Jalali date to a Gregorian (year, month, day) tuple."""
    jy2 = jy - 979
    days = 365 * jy2 + (jy2 // 33) * 8 + (jy2 % 33 + 3) // 4
    days += sum(JALALI_MONTH_DAYS[: jm - 1]) + (jd - 1)
    g = days + 79
    gy = 1600 + 400 * (g // 146097)
    g %= 146097
    leap = True
    if g >= 36525:
        g -= 1
        gy += 100 * (g // 36524)
        g %= 36524
        if g >= 365:
            g += 1
        else:
            leap = False
    gy += 4 * (g // 1461)
    g %= 1461
    if g >= 366:
        leap = False
        g -= 1
        gy += g // 365
        g %= 365
    gd = g + 1
    for gm, mdays in enumerate([31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31], start=1):
        if gd <= mdays:
            return gy, gm, gd
        gd -= mdays


def jalali_text_to_iso(text):
    """Finds a Jalali date such as 1405/09/19 in the text and returns it as YYYY-MM-DD, or None."""
    match = JALALI_DATE.search(text)
    if not match:
        return None
    jy, jm, jd = (int(part) for part in match.groups())
    if not (1300 <= jy <= 1600 and 1 <= jm <= 12 and 1 <= jd <= 31):
        return None
    gy, gm, gd = jalali_to_gregorian(jy, jm, jd)
    return f"{gy:04d}-{gm:02d}-{gd:02d}"
