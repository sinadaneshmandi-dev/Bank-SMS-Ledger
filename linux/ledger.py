"""Storage, SMS parsing, Excel import and export, reports and PDF export for the Linux version.

The rules mirror the Android app's Sms.kt, Xlsx.kt, Reports.kt and Pdf.kt.
"""

import hashlib
import os
import re
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import arabic_reshaper
from bidi.algorithm import get_display
from openpyxl import Workbook, load_workbook
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

DB_PATH = Path.home() / ".local" / "share" / "bank-sms-ledger" / "ledger.db"
FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/TTF/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
]

INCOME = "INCOME"
EXPENSE = "EXPENSE"

EXPENSE_WORDS = ["برداشت", "خرید", "پرداخت", "withdraw", "debit", "purchase"]
INCOME_WORDS = ["واریز", "دریافت", "deposit", "credit", "received"]
LABELED_AMOUNT = re.compile(r"(?:مبلغ|amount)\D{0,20}?(\d[\d,٬.]*)", re.IGNORECASE)
ANY_AMOUNT = re.compile(r"\d[\d,٬]*\d")
BALANCE = re.compile(r"(?:موجودی|مانده)\D{0,20}?(\d[\d,٬]*)")

_DIGIT_MAP = {
    **{0x6F0 + i: str(i) for i in range(10)},
    **{0x660 + i: str(i) for i in range(10)},
}
_LETTER_MAP = str.maketrans({0x064A: "\u06cc", 0x0643: "\u06a9"})


@dataclass
class Tx:
    id: int
    day: str  # YYYY-MM-DD
    amount: int
    type: str
    category: str
    description: str
    source: str
    balance: int | None = None  # account balance printed in the SMS, when there is one


@dataclass
class Report:
    title: str
    header: list
    rows: list

    def table(self):
        return [self.header] + self.rows

    def lines(self):
        return [
            " | ".join(f"{cell:,}" if isinstance(cell, int) else str(cell) for cell in row)
            for row in self.table()
        ]


def normalize_digits(text):
    """Converts Persian and Arabic-Indic digits to ASCII digits."""
    return text.translate(_DIGIT_MAP)


def to_amount(text):
    """Keeps only the digits, so '1,250,000' becomes 1250000. Returns None when there are none."""
    digits = "".join(ch for ch in normalize_digits(text) if ch.isdigit())
    return int(digits) if digits else None


class Ledger:
    def __init__(self, path=DB_PATH):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path)
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS tx ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "day TEXT NOT NULL, "
            "amount INTEGER NOT NULL, "
            "type TEXT NOT NULL, "
            "category TEXT NOT NULL, "
            "description TEXT NOT NULL, "
            "source TEXT NOT NULL, "
            "dedupe_key TEXT UNIQUE)"
        )
        # Databases created before the balance column existed need it added
        columns = [row[1] for row in self.conn.execute("PRAGMA table_info(tx)")]
        if "balance" not in columns:
            self.conn.execute("ALTER TABLE tx ADD COLUMN balance INTEGER")
        self.conn.commit()

    def insert(self, tx, key=None):
        """Stores the transaction. Returns False when a transaction with the same key already exists."""
        cursor = self.conn.execute(
            "INSERT OR IGNORE INTO tx (day, amount, type, category, description, source, dedupe_key, balance) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (tx.day, tx.amount, tx.type, tx.category, tx.description, tx.source, key, tx.balance),
        )
        self.conn.commit()
        return cursor.rowcount == 1

    def all(self):
        rows = self.conn.execute(
            "SELECT id, day, amount, type, category, description, source, balance "
            "FROM tx ORDER BY day DESC, id DESC"
        ).fetchall()
        return [Tx(*row) for row in rows]

    def delete(self, tx_id):
        self.conn.execute("DELETE FROM tx WHERE id = ?", (tx_id,))
        self.conn.commit()


JALALI_MONTH_DAYS = [31, 31, 31, 31, 31, 31, 30, 30, 30, 30, 30, 29]
JALALI_DATE = re.compile(r"(\d{4})/(\d{1,2})/(\d{1,2})")


def jalali_to_gregorian(jy, jm, jd):
    """Converts a Jalali (Persian) date to a Gregorian (year, month, day) tuple."""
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


def parse_sms(body, day):
    """Turns a bank SMS into a transaction and its dedupe key, or None when it is not a bank movement."""
    # Banks often write Arabic yeh and kaf (ي, ك), while the keywords use Persian ones (ی, ک)
    text = normalize_digits(body).translate(_LETTER_MAP)
    lower = text.lower()
    if any(word in lower for word in EXPENSE_WORDS):
        kind = EXPENSE
    elif any(word in lower for word in INCOME_WORDS):
        kind = INCOME
    else:
        return None
    amount = find_amount(text)
    if amount is None:
        return None
    key = "sms:" + hashlib.sha256(body.encode("utf-8")).hexdigest()
    sms_day = jalali_text_to_iso(text) or day
    return Tx(0, sms_day, amount, kind, "سایر", body.strip()[:200], "پیامک", find_balance(text)), key


def find_balance(text):
    """Returns the account balance printed in the SMS (موجودی or مانده), or None."""
    match = BALANCE.search(text)
    return to_amount(match.group(1)) if match else None


def find_amount(text):
    labeled = LABELED_AMOUNT.search(text)
    if labeled:
        raw = labeled.group(1)
    else:
        match = ANY_AMOUNT.search(text)
        if not match:
            return None
        raw = match.group(0)
    return to_amount(raw.split(".")[0])


def import_xlsx(ledger, path):
    """Reads the first sheet: date, type, amount, category, description. The first row is a header."""
    sheet = load_workbook(path, data_only=True).worksheets[0]
    added = 0
    for row in list(sheet.iter_rows(values_only=True))[1:]:
        parsed = _row_to_tx(row)
        if parsed and ledger.insert(*parsed):
            added += 1
    return added


def _row_to_tx(row):
    cells = (list(row) + [None] * 5)[:5]
    day = _parse_day(cells[0])
    amount = _parse_amount(cells[2])
    if day is None or amount is None:
        return None
    type_text = str(cells[1] or "")
    kind = INCOME if ("درآمد" in type_text or "واریز" in type_text) else EXPENSE
    category = str(cells[3] or "").strip() or "سایر"
    description = str(cells[4] or "")
    tx = Tx(0, day, amount, kind, category, description, "اکسل")
    return tx, f"xlsx:{day}:{kind}:{amount}:{description}"


def _parse_day(value):
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = normalize_digits(str(value or "")).strip().replace("/", "-")
    try:
        return datetime.strptime(text, "%Y-%m-%d").date().isoformat()
    except ValueError:
        return None


def _parse_amount(value):
    if isinstance(value, (int, float)):
        return int(value)
    return to_amount(str(value or "").split(".")[0])


def export_xlsx(report, path):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Report"
    for row in report.table():
        sheet.append(list(row))
    workbook.save(path)


def monthly_report(txs):
    months = {}
    for tx in txs:
        income, expense = months.get(tx.day[:7], (0, 0))
        if tx.type == INCOME:
            income += tx.amount
        else:
            expense += tx.amount
        months[tx.day[:7]] = (income, expense)
    rows = [
        [month, income, expense, income - expense]
        for month, (income, expense) in sorted(months.items(), reverse=True)
    ]
    return Report("گزارش ماهانه", ["ماه", "درآمد", "هزینه", "مانده"], rows)


def category_report(txs, month):
    totals = {}
    for tx in txs:
        if tx.type == EXPENSE and tx.day[:7] == month:
            totals[tx.category] = totals.get(tx.category, 0) + tx.amount
    rows = [[category, total] for category, total in sorted(totals.items(), key=lambda item: item[1], reverse=True)]
    return Report(f"هزینه به تفکیک دسته - {month}", ["دسته", "مبلغ"], rows)


def all_report(txs):
    rows = [
        [tx.day, "درآمد" if tx.type == INCOME else "هزینه", tx.amount, tx.category, tx.description, tx.source]
        for tx in txs
    ]
    return Report("همه تراکنش‌ها", ["تاریخ", "نوع", "مبلغ", "دسته", "شرح", "منبع"], rows)


def _font_name():
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            pdfmetrics.registerFont(TTFont("AppFont", path))
            return "AppFont"
    return "Helvetica"


def shape(text):
    """Joins Persian letters and reorders the line right to left for display (PDF and Tk widgets)."""
    return get_display(arabic_reshaper.reshape(text))


def export_pdf(report, path):
    font = _font_name()
    width, height = A4
    margin = 40
    line_height = 18
    pdf = canvas.Canvas(str(path), pagesize=A4)

    pdf.setFont(font, 16)
    y = height - margin
    pdf.drawRightString(width - margin, y, shape(report.title))
    y -= 2 * line_height

    pdf.setFont(font, 11)
    for line in report.lines():
        if y < margin:
            pdf.showPage()
            pdf.setFont(font, 11)
            y = height - margin
        pdf.drawRightString(width - margin, y, shape(line))
        y -= line_height

    pdf.save()
