"""Storage, SMS parsing, Excel import and export, reports and PDF export for the Linux version.

The rules mirror the Android app's Sms.kt, Xlsx.kt, Reports.kt and Pdf.kt.
"""

import hashlib
import itertools
import logging
import logging.handlers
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

DATA_DIR = Path.home() / ".local" / "share" / "bank-sms-ledger"
DB_PATH = DATA_DIR / "ledger.db"
LOG_PATH = DATA_DIR / "log" / "bank-sms-ledger.log"
FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/TTF/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
]

DEFAULT_ACCOUNT = "حساب اصلی"

INCOME = "INCOME"
EXPENSE = "EXPENSE"

EXPENSE_WORDS = ["برداشت", "خرید", "پرداخت", "withdraw", "debit", "purchase"]
INCOME_WORDS = ["واریز", "دریافت", "deposit", "credit", "received"]
LABELED_AMOUNT = re.compile(r"(?:مبلغ|amount)\D{0,20}?(\d[\d,٬.]*)", re.IGNORECASE)
ANY_AMOUNT = re.compile(r"\d[\d,٬]*\d")
BALANCE = re.compile(r"(?:موجودی|مانده)\D{0,20}?(\d[\d,٬]*)")
BANK_NAME = re.compile(r"بانک\s+([آ-یA-Za-z]{2,20})")

_DIGIT_MAP = {
    **{0x6F0 + i: str(i) for i in range(10)},
    **{0x660 + i: str(i) for i in range(10)},
}
_LETTER_MAP = str.maketrans({0x064A: "\u06cc", 0x0643: "\u06a9"})


def log_path():
    return LOG_PATH


def setup_logging():
    """Debug lines go to a rotating log file, warnings and above to the terminal too."""
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("bankledger")
    if logger.handlers:
        return logger
    logger.setLevel(logging.DEBUG)
    file_handler = logging.handlers.RotatingFileHandler(
        LOG_PATH, maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    file_handler.setLevel(logging.DEBUG)
    logger.addHandler(file_handler)
    console = logging.StreamHandler()
    console.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
    console.setLevel(logging.INFO)
    logger.addHandler(console)
    logger.info("logging started, file: %s", LOG_PATH)
    return logger


log = setup_logging()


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
    account: str = DEFAULT_ACCOUNT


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
            "dedupe_key TEXT UNIQUE, "
            "balance INTEGER, "
            "account TEXT NOT NULL DEFAULT 'حساب اصلی')"
        )
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS account (name TEXT PRIMARY KEY, bank TEXT)"
        )
        # Databases created by an older version need the newer columns
        columns = [row[1] for row in self.conn.execute("PRAGMA table_info(tx)")]
        if "balance" not in columns:
            self.conn.execute("ALTER TABLE tx ADD COLUMN balance INTEGER")
        if "account" not in columns:
            self.conn.execute("ALTER TABLE tx ADD COLUMN account TEXT NOT NULL DEFAULT 'حساب اصلی'")
        self.conn.execute("INSERT OR IGNORE INTO account (name) VALUES (?)", (DEFAULT_ACCOUNT,))
        self.conn.commit()

    def insert(self, tx, key=None):
        """Stores the transaction. Returns False when a transaction with the same key already exists."""
        self.ensure_account(tx.account)
        cursor = self.conn.execute(
            "INSERT OR IGNORE INTO tx "
            "(day, amount, type, category, description, source, dedupe_key, balance, account) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (tx.day, tx.amount, tx.type, tx.category, tx.description, tx.source, key, tx.balance, tx.account),
        )
        self.conn.commit()
        return cursor.rowcount == 1

    def all(self, account=None):
        """All transactions, newest first, or only one account's when account is given."""
        query = "SELECT id, day, amount, type, category, description, source, balance, account FROM tx"
        params = ()
        if account:
            query += " WHERE account = ?"
            params = (account,)
        rows = self.conn.execute(query + " ORDER BY day DESC, id DESC", params).fetchall()
        return [Tx(*row) for row in rows]

    def account_names(self):
        """Named accounts only, so the default account does not appear in the account list."""
        rows = self.conn.execute("SELECT name FROM account WHERE name != ? ORDER BY name", (DEFAULT_ACCOUNT,))
        return [row[0] for row in rows]

    def ensure_account(self, name, bank=None):
        """Adds the account when it is not known yet, and returns its name."""
        name = (name or DEFAULT_ACCOUNT).strip() or DEFAULT_ACCOUNT
        self.conn.execute("INSERT OR IGNORE INTO account (name, bank) VALUES (?, ?)", (name, bank))
        self.conn.commit()
        return name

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


def detect_bank(text):
    """Finds the bank name written in the SMS ("بانک شهر") and returns it, or None."""
    match = BANK_NAME.search(text)
    return f"بانک {match.group(1)}" if match else None


def parse_sms(body, day, account=None):
    """Turns a bank SMS into a transaction and its dedupe key, or None when it is not a bank movement.

    The account is the one given, else the bank named in the SMS, else the default account.
    """
    # Banks often write Arabic yeh and kaf (ي, ك), while the keywords use Persian ones (ی, ک)
    text = normalize_digits(body).translate(_LETTER_MAP)
    lower = text.lower()
    if any(word in lower for word in EXPENSE_WORDS):
        kind = EXPENSE
    elif any(word in lower for word in INCOME_WORDS):
        kind = INCOME
    else:
        log.debug("sms skipped, no debit or credit keyword: %s", body.strip()[:80])
        return None
    amount = find_amount(text)
    if amount is None:
        log.debug("sms skipped, no readable amount: %s", body.strip()[:80])
        return None
    key = "sms:" + hashlib.sha256(body.encode("utf-8")).hexdigest()
    sms_day = jalali_text_to_iso(text) or day
    sms_account = account or detect_bank(text) or DEFAULT_ACCOUNT
    return (
        Tx(0, sms_day, amount, kind, "سایر", body.strip()[:200], "پیامک", find_balance(text), sms_account),
        key,
    )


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


def import_xlsx(ledger, path, account=None):
    """Reads the first sheet: date, type, amount, category, description. The first row is a header."""
    sheet = load_workbook(path, data_only=True).worksheets[0]
    added = 0
    for row in list(sheet.iter_rows(values_only=True))[1:]:
        parsed = _row_to_tx(row, account)
        if parsed and ledger.insert(*parsed):
            added += 1
    return added


def _row_to_tx(row, account=None):
    cells = (list(row) + [None] * 5)[:5]
    day = _parse_day(cells[0])
    amount = _parse_amount(cells[2])
    if day is None or amount is None:
        return None
    type_text = str(cells[1] or "")
    kind = INCOME if ("درآمد" in type_text or "واریز" in type_text) else EXPENSE
    category = str(cells[3] or "").strip() or "سایر"
    description = str(cells[4] or "")
    tx = Tx(0, day, amount, kind, category, description, "اکسل", None, account or DEFAULT_ACCOUNT)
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


def account_balance(txs):
    """Balance of one account: its newest printed balance plus every movement after it.

    An account with no printed balance starts from zero, so its balance is the sum of its movements.
    """
    ordered = sorted(txs, key=lambda tx: (tx.day, tx.id))
    anchor = max((index for index, tx in enumerate(ordered) if tx.balance is not None), default=None)
    balance = ordered[anchor].balance if anchor is not None else 0
    start = anchor + 1 if anchor is not None else 0
    for tx in ordered[start:]:
        balance += tx.amount if tx.type == INCOME else -tx.amount
    return balance


def total_balance(txs):
    """Sum of every account's balance, each worked out on its own."""
    by_account = {}
    for tx in txs:
        by_account.setdefault(tx.account, []).append(tx)
    return sum(account_balance(group) for group in by_account.values())


# ---------- bank statement PDF ----------

PDF_AMOUNT = r"(?:\d{1,3}(?:,\d{3})+|0)"
PDF_FOUR_AMOUNTS = re.compile(rf"(?<![\d,]){PDF_AMOUNT}\s+{PDF_AMOUNT}\s+{PDF_AMOUNT}\s+{PDF_AMOUNT}(?![\d,])")
# Most rows print time, date, document number and transaction number in that order
PDF_TIMED_ROW = re.compile(r"(\d{2}:\d{2}:\d{2})\s+(1\d{3}/\d{2}/\d{2})\s+(\d{6,})\s+(\d{6,})")
# Fee rows print transaction number, document number, date and time in that order
PDF_REVERSED_ROW = re.compile(r"(\d{6,})\s+(\d{6,})\s+(1\d{3}/\d{2}/\d{2})\s+(\d{2}:\d{2}:\d{2})")
INVISIBLE_MARKS = re.compile(r"[\u200c-\u200f\u202a-\u202e\u2066-\u2069]")


def _candidate_balances(values):
    """Every (balance before, withdrawal, deposit, balance after) reading of four printed amounts that adds up.

    Two readings can add up at once (a deposit and a balance can swap roles), so the caller picks with the chain.
    """
    found = []
    for before, withdraw, deposit, after in itertools.permutations(values):
        if before - withdraw + deposit == after and (withdraw == 0 or deposit == 0):
            if (before, withdraw, deposit, after) not in found:
                found.append((before, withdraw, deposit, after))
    return found


def _resolve_chain(rows):
    """Picks one reading per row. Rows are newest first; the chain runs from the oldest row to the newest.

    A row's balance before must equal the balance after of the row before it in time. Where the chain
    cannot decide, the first reading is used, and the number of places where the chain breaks is returned.
    """
    breaks = 0
    expected = None
    ordered = list(reversed(rows))
    for index, row in enumerate(ordered):
        options = row["options"]
        if not options:
            row["solved"] = None
            expected = None
            continue
        chosen = None
        if expected is not None:
            chosen = next((opt for opt in options if opt[0] == expected), None)
            if chosen is None:
                breaks += 1
        if chosen is None:
            chosen = options[0]
            if len(options) > 1 and index + 1 < len(ordered) and ordered[index + 1]["options"]:
                newer_befores = {opt[0] for opt in ordered[index + 1]["options"]}
                chosen = next((opt for opt in options if opt[3] in newer_befores), chosen)
        row["solved"] = chosen
        expected = chosen[3]
    return breaks


def parse_statement_pdf(path):
    """Reads a bank statement and returns its rows, newest first, and the number of places the balance chain breaks.

    Rows are found by their dates, times and numbers, not by Persian text, so the text layer's
    right-to-left order and letter shaping do not matter.
    """
    from pypdf import PdfReader  # imported here so the rest of the app still starts without pypdf

    text = "\n".join(page.extract_text() or "" for page in PdfReader(path).pages)
    text = INVISIBLE_MARKS.sub(" ", normalize_digits(text))

    anchors = []
    for match in PDF_TIMED_ROW.finditer(text):
        _time, day, _document, tx_id = match.groups()
        anchors.append((match.start(), day, tx_id))
    for match in PDF_REVERSED_ROW.finditer(text):
        tx_id, _document, day, _time = match.groups()
        anchors.append((match.start(), day, tx_id))
    anchors.sort()

    amounts = list(PDF_FOUR_AMOUNTS.finditer(text))
    if not amounts or len(amounts) != len(anchors):
        raise ValueError(f"{len(amounts)} ردیف مبلغ و {len(anchors)} ردیف تاریخ خوانده شد؛ ساختار فایل فرق دارد")

    rows = []
    for match, (_position, day, tx_id) in zip(amounts, anchors):
        iso_day = jalali_text_to_iso(day)
        values = [to_amount(part) for part in match.group(0).split()]
        options = _candidate_balances(values) if iso_day else []
        if not options:
            log.warning("pdf row %s could not be read", tx_id)
        rows.append({"tx_id": tx_id, "day": iso_day, "options": options})

    breaks = _resolve_chain(rows)
    return rows, breaks


def import_statement_pdf(ledger, path, account):
    """Stores the statement's movements in one account. Returns added, duplicates, skipped and balance breaks."""
    rows, breaks = parse_statement_pdf(path)
    added = duplicates = skipped = 0
    # The statement lists newest first; insert oldest first so ids follow the order of movements
    for row in reversed(rows):
        solved = row["solved"]
        if solved is None or row["day"] is None:
            skipped += 1
            continue
        _before, withdraw, deposit, after = solved
        kind, amount = (EXPENSE, withdraw) if withdraw else (INCOME, deposit)
        if amount == 0:
            skipped += 1
            continue
        tx = Tx(0, row["day"], amount, kind, "سایر", f"تراکنش {row['tx_id']}", "صورت‌حساب", after, account)
        if ledger.insert(tx, f"pdf:{row['tx_id']}"):
            added += 1
        else:
            duplicates += 1
    log.info("statement import: %s added, %s duplicates, %s skipped, %s balance breaks",
             added, duplicates, skipped, breaks)
    return added, duplicates, skipped, breaks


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
        [tx.day, tx.account, "درآمد" if tx.type == INCOME else "هزینه", tx.amount, tx.category, tx.description, tx.source]
        for tx in txs
    ]
    return Report("همه تراکنش‌ها", ["تاریخ", "حساب", "نوع", "مبلغ", "دسته", "شرح", "منبع"], rows)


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
