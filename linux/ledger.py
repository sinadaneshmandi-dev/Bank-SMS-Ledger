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
SOURCE_SMS = "پیامک"
SOURCE_PDF = "صورت‌حساب"
SOURCE_MANUAL = "دستی"
SOURCE_EXCEL = "اکسل"

INCOME = "INCOME"
EXPENSE = "EXPENSE"

REVIEW = "نیازمند بازبینی"
OTHER = "سایر"
TRANSFER = "انتقال"
FEE = "کارمزد"
BILLS = "قبوض"
INTERNET = "اینترنت و موبایل"
FOOD = "خوراک و دارو"
SHOPPING = "خرید"
SALARY = "حقوق"
OTHER_INCOME = "درآمد دیگر"
CATEGORIES = [OTHER, FOOD, SHOPPING, BILLS, INTERNET, FEE, TRANSFER, SALARY, OTHER_INCOME]

EXPENSE_WORDS = ["برداشت", "خرید", "پرداخت", "کاهش اعتبار", "withdraw", "debit", "purchase"]
INCOME_WORDS = ["واریز", "دریافت", "افزایش اعتبار", "deposit", "credit", "received"]
KNOWN_BANKS = [
    "شهر", "ملت", "پاسارگاد", "سامان", "ملی", "تجارت", "صادرات", "پارسیان", "کشاورزی", "مسکن", "رفاه",
    "سپه", "مهر", "ایران زمین", "اقتصاد نوین", "پست بانک", "آینده", "سرمایه", "گردشگری", "انصار",
    "کارآفرین", "خاورمیانه", "توسعه تعاون",
]
NUMBER_WITH_UNIT = re.compile(
    r"(?<![\d/.])(\d{1,3}(?:[,٬]\d{3})+|\d+)(?![\d/:])\s*(هزار\s*)?(ریال|تومان|تومن)?"
)
LABELED_AMOUNT = re.compile(r"(?:مبلغ|amount)(?:\s+تراکنش)?\s*[:：]?\s*" + NUMBER_WITH_UNIT.pattern, re.IGNORECASE)
BALANCE = re.compile(r"(?:موجودی|مانده)(?:\s+حساب)?\s*[:：]?\s*" + NUMBER_WITH_UNIT.pattern)
DATE_OR_TIME = re.compile(r"\d{4}/\d{1,2}/\d{1,2}|\d{1,2}:\d{2}(?::\d{2})?")
BANK_NAME = re.compile(
    r"بانک\s+(?:قرض\s*الحسنه\s+)?(" + "|".join(re.escape(name) for name in sorted(KNOWN_BANKS, key=len, reverse=True)) + r")(?![\u0600-\u06ff])"
)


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
    amount: int  # toman
    type: str
    category: str
    description: str
    source: str
    balance: int | None = None  # account balance printed in the SMS, when there is one
    account: str = DEFAULT_ACCOUNT
    key: str | None = None


@dataclass
class Report:
    title: str
    header: list
    rows: list
    pie: list | None = None
    bars: list | None = None
    income_pie: list | None = None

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


def normalize_text(text):
    """Normalizes Persian/Arabic variants and zero-width separators for matching."""
    return normalize_digits(text).translate(_LETTER_MAP).replace("\u200c", " ")


def to_amount(text):
    """Keeps only the digits, so '1,250,000' becomes 1250000. Returns None when there are none."""
    digits = "".join(ch for ch in normalize_digits(text) if ch.isdigit())
    return int(digits) if digits else None


class Ledger:
    DB_VERSION = 2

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
        self.conn.execute("CREATE TABLE IF NOT EXISTS account (name TEXT PRIMARY KEY, bank TEXT)")
        columns = [row[1] for row in self.conn.execute("PRAGMA table_info(tx)")]
        if "balance" not in columns:
            self.conn.execute("ALTER TABLE tx ADD COLUMN balance INTEGER")
        if "account" not in columns:
            self.conn.execute("ALTER TABLE tx ADD COLUMN account TEXT NOT NULL DEFAULT 'حساب اصلی'")
        self.conn.execute("CREATE TABLE IF NOT EXISTS skip (dedupe_key TEXT PRIMARY KEY)")
        self.conn.execute("CREATE TABLE IF NOT EXISTS ignore_word (word TEXT PRIMARY KEY)")
        version = self.conn.execute("PRAGMA user_version").fetchone()[0]
        if version < self.DB_VERSION:
            # Earlier releases stored rial. Old SMS imports are held for review until strict parsing can repair them.
            self.conn.execute("UPDATE tx SET amount = amount / 10, balance = CASE WHEN balance IS NULL THEN NULL ELSE balance / 10 END")
            self.conn.execute("UPDATE tx SET category = ? WHERE source = ?", (REVIEW, SOURCE_SMS))
            self.conn.execute(f"PRAGMA user_version = {self.DB_VERSION}")
        self.conn.execute("INSERT OR IGNORE INTO account (name) VALUES (?)", (DEFAULT_ACCOUNT,))
        self.conn.commit()

    def insert(self, tx, key=None):
        """Stores a transaction; deleted SMS keys stay skipped, and strict parsing repairs review rows only."""
        self.ensure_account(tx.account)
        if key and self.is_skipped(key):
            return False
        cursor = self.conn.execute(
            "INSERT OR IGNORE INTO tx "
            "(day, amount, type, category, description, source, dedupe_key, balance, account) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (tx.day, tx.amount, tx.type, tx.category, tx.description, tx.source, key, tx.balance, tx.account),
        )
        if cursor.rowcount == 1:
            self.conn.commit()
            return True
        if key and tx.source == SOURCE_SMS:
            repaired = self.conn.execute(
                "UPDATE tx SET day = ?, amount = ?, type = ?, category = ?, description = ?, balance = ?, account = ? "
                "WHERE dedupe_key = ? AND category = ? AND source = ?",
                (tx.day, tx.amount, tx.type, tx.category, tx.description, tx.balance, tx.account, key, REVIEW, SOURCE_SMS),
            )
            if repaired.rowcount:
                self.conn.commit()
                return True
        self.conn.commit()
        return False

    def update(self, tx):
        self.ensure_account(tx.account)
        self.conn.execute(
            "UPDATE tx SET day = ?, amount = ?, type = ?, category = ?, description = ?, account = ? WHERE id = ?",
            (tx.day, tx.amount, tx.type, tx.category, tx.description, tx.account, tx.id),
        )
        self.conn.commit()

    def all(self, account=None):
        """All transactions, newest first, or only one account's when account is given."""
        query = "SELECT id, day, amount, type, category, description, source, balance, account, dedupe_key FROM tx"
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

    def is_skipped(self, key):
        return self.conn.execute("SELECT 1 FROM skip WHERE dedupe_key = ?", (key,)).fetchone() is not None

    def delete(self, tx_id):
        row = self.conn.execute("SELECT dedupe_key FROM tx WHERE id = ?", (tx_id,)).fetchone()
        if row and row[0]:
            self.conn.execute("INSERT OR IGNORE INTO skip (dedupe_key) VALUES (?)", (row[0],))
        self.conn.execute("DELETE FROM tx WHERE id = ?", (tx_id,))
        self.conn.commit()

    def ignored_words(self):
        return [row[0] for row in self.conn.execute("SELECT word FROM ignore_word ORDER BY word")]

    def add_ignored_word(self, word):
        word = (word or "").strip()
        if word:
            self.conn.execute("INSERT OR IGNORE INTO ignore_word (word) VALUES (?)", (word,))
            self.conn.commit()

    def remove_ignored_word(self, word):
        self.conn.execute("DELETE FROM ignore_word WHERE word = ?", (word,))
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
    """Finds a recognized bank name written in the SMS and returns it, or None."""
    match = BANK_NAME.search(normalize_text(text))
    return f"بانک {match.group(1)}" if match else None


def guess_category(text, kind):
    """Guesses a useful category from the bank description; users can change it later."""
    normalized = normalize_text(text)
    rules = [
        (TRANSFER, ("انتقال", "افزایش اعتبار", "کاهش اعتبار")),
        (FEE, ("کارمزد",)),
        (BILLS, ("قبض", "آب", "برق", "گاز")),
        (INTERNET, ("اینترنت", "شارژ", "سیم کارت", "اپراتور", "ارتباطات", "بسته ماهانه")),
        (FOOD, ("مارکت", "سوپر", "نانوایی", "میوه", "کافه", "رستوران", "غذا", "داروخانه", "شیرینی", "لبنیات", "نان")),
        (SHOPPING, ("خرید", "پوشاک", "آرایشی", "لوازم", "کالا", "فروشگاه", "بازارچه")),
    ]
    for category, words in rules:
        if any(word in normalized for word in words):
            return category
    if kind == INCOME:
        return SALARY if "حقوق" in normalized else OTHER_INCOME
    return OTHER


def countable(txs):
    """Movement between a user's accounts and legacy items awaiting review do not count as income or expense."""
    return [tx for tx in txs if tx.category not in (TRANSFER, REVIEW)]


def parse_sms(body, day, account=None, ignored_words=()):
    """Returns a strict bank SMS transaction in toman, and its stable dedupe key, or None."""
    text = normalize_text(body)
    lower = text.casefold()
    ignored = next((word for word in ignored_words if normalize_text(word).casefold() in lower), None)
    if ignored:
        log.debug("sms skipped, ignored word %r: %s", ignored, body.strip()[:80])
        return None
    if any(word in lower for word in EXPENSE_WORDS):
        kind = EXPENSE
    elif any(word in lower for word in INCOME_WORDS):
        kind = INCOME
    else:
        log.debug("sms skipped, no debit or credit keyword: %s", body.strip()[:80])
        return None

    bank = detect_bank(text)
    balance = find_balance(text)
    if bank is None and balance is None:
        log.debug("sms skipped, not recognized as a bank message: %s", body.strip()[:80])
        return None
    amount = find_amount(text)
    if amount is None or amount <= 0:
        log.debug("sms skipped, no reliable amount: %s", body.strip()[:80])
        return None

    key = "sms:" + hashlib.sha256(body.encode("utf-8")).hexdigest()
    sms_day = jalali_text_to_iso(text) or day
    sms_account = account or bank or DEFAULT_ACCOUNT
    tx = Tx(
        0, sms_day, amount, kind, guess_category(text, kind), body.strip()[:200], SOURCE_SMS, balance, sms_account
    )
    return tx, key


def amount_toman(match):
    """Parses one labeled or unit-bearing amount; Rial is the default bank unit."""
    printed = match.group(1)
    digits = "".join(ch for ch in printed if ch.isdigit())
    if not digits or (len(digits) >= 9 and "," not in printed and "٬" not in printed):
        return None
    value = int(digits)
    if match.group(2):
        value *= 1000
    if match.group(3) in ("تومان", "تومن"):
        return value
    return value // 10


def find_balance(text):
    """Returns the account balance printed in the SMS (موجودی or مانده), in toman."""
    match = BALANCE.search(DATE_OR_TIME.sub(" ", text))
    return amount_toman(match) if match else None


def find_amount(text):
    """Uses an explicit amount label or currency unit; unrelated reference numbers are never guessed."""
    cleaned = DATE_OR_TIME.sub(" ", text)
    labeled = LABELED_AMOUNT.search(cleaned)
    if labeled:
        amount = amount_toman(labeled)
        if amount is not None:
            return amount
    for match in NUMBER_WITH_UNIT.finditer(cleaned):
        if match.group(3):
            amount = amount_toman(match)
            if amount is not None:
                return amount
    return None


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
    description = str(cells[4] or "")
    category = str(cells[3] or "").strip() or guess_category(description, kind)
    tx = Tx(0, day, amount, kind, category, description, SOURCE_EXCEL, None, account or DEFAULT_ACCOUNT)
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
    ordered = sorted((tx for tx in txs if tx.category != REVIEW), key=lambda tx: (tx.day, tx.id))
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
        tx = Tx(0, row["day"], amount // 10, kind, OTHER, f"تراکنش {row['tx_id']}", SOURCE_PDF, after // 10, account)
        if ledger.insert(tx, f"pdf:{row['tx_id']}"):
            added += 1
        else:
            duplicates += 1
    log.info("statement import: %s added, %s duplicates, %s skipped, %s balance breaks",
             added, duplicates, skipped, breaks)
    return added, duplicates, skipped, breaks


def excel_sheets(report):
    sheets = [("Report", report.table())]
    if report.pie:
        sheets.append(("هزینه‌ها", [["دسته", "مبلغ (تومان)"]] + [[name, amount] for name, amount in report.pie]))
    if report.income_pie:
        sheets.append(("درآمدها", [["دسته", "مبلغ (تومان)"]] + [[name, amount] for name, amount in report.income_pie]))
    if report.bars:
        sheets.append(("ماهانه", [["ماه", "درآمد (تومان)", "هزینه (تومان)"]] + [list(row) for row in report.bars]))
    return sheets


def export_xlsx(report, path):
    workbook = Workbook()
    for index, (name, rows) in enumerate(excel_sheets(report)):
        sheet = workbook.active if index == 0 else workbook.create_sheet()
        sheet.title = name[:31]
        for row in rows:
            sheet.append(list(row))
        sheet.freeze_panes = "A2"
        if sheet.max_row > 1:
            sheet.auto_filter.ref = sheet.dimensions
        for column in sheet.columns:
            letter = column[0].column_letter
            width = min(60, max(12, max(len(str(cell.value or "")) for cell in column) + 2))
            sheet.column_dimensions[letter].width = width
    workbook.save(path)


def monthly_totals(txs):
    months = {}
    for tx in countable(txs):
        income, expense = months.get(tx.day[:7], (0, 0))
        if tx.type == INCOME:
            income += tx.amount
        else:
            expense += tx.amount
        months[tx.day[:7]] = (income, expense)
    return [(month, *months[month]) for month in sorted(months)]


def category_totals(txs, month, kind):
    totals = {}
    for tx in countable(txs):
        if tx.type == kind and (month is None or tx.day[:7] == month):
            totals[tx.category] = totals.get(tx.category, 0) + tx.amount
    return sorted(totals.items(), key=lambda item: item[1], reverse=True)


def percent(part, total):
    return "0%" if total == 0 else f"{100 * part / total:.0f}%"


def monthly_report(txs):
    months = monthly_totals(txs)
    rows = [[month, income, expense, income - expense] for month, income, expense in reversed(months)]
    return Report(
        "گزارش ماهانه (تومان)", ["ماه", "درآمد", "هزینه", "مانده"], rows,
        bars=[tuple(row) for row in months[-6:]],
    )


def category_report(txs, month):
    expenses = category_totals(txs, month, EXPENSE)
    incomes = category_totals(txs, month, INCOME)
    expense_total = sum(value for _, value in expenses)
    income_total = sum(value for _, value in incomes)
    rows = [["هزینه", name, value, percent(value, expense_total)] for name, value in expenses]
    rows += [["درآمد", name, value, percent(value, income_total)] for name, value in incomes]
    return Report(
        f"درآمد و هزینه به تفکیک دسته - {month} (تومان)",
        ["نوع", "دسته", "مبلغ", "درصد"], rows, pie=expenses, income_pie=incomes,
    )


def savings_report(txs):
    current_month = date.today().strftime("%Y-%m")
    full_months = [row for row in monthly_totals(txs) if row[0] < current_month][-3:]
    if full_months:
        average_income = sum(row[1] for row in full_months) // len(full_months)
        average_expense = sum(row[2] for row in full_months) // len(full_months)
    else:
        average_income = average_expense = 0
    buffer = average_income * 15 // 100
    remainder = average_income - average_expense - buffer
    suggested = max(0, remainder // 2)
    if not full_months:
        note = "برای پیشنهاد پس‌انداز، دست‌کم یک ماه کامل داده لازم است."
    elif average_expense > average_income:
        note = "هزینه‌ها از درآمد بیشتر است؛ فعلاً پس‌انداز پیشنهاد نمی‌شود."
    elif remainder <= 0:
        note = "درآمد با هزینه و حاشیه امن جور درنمی‌آید؛ اول هزینه‌ها را کم کنید."
    else:
        note = f"پیشنهاد تقریبی: ماهانه حدود {suggested:,} تومان کنار بگذارید؛ این تضمین نیست."
    rows = [
        ["میانگین درآمد ماهانه", average_income],
        ["میانگین هزینه ماهانه", average_expense],
        ["حاشیه امن (۱۵٪ درآمد)", buffer],
        ["پیشنهاد پس‌انداز ماهانه", suggested],
        [note, ""],
    ]
    current_expenses = category_totals(txs, current_month, EXPENSE)
    return Report(
        "برآورد پس‌انداز (تومان)", ["شرح", "مبلغ"], rows,
        pie=current_expenses, bars=[tuple(row) for row in monthly_totals(txs)[-6:]],
    )


def all_report(txs):
    rows = [
        [tx.day, tx.account, "درآمد" if tx.type == INCOME else "هزینه", tx.amount, tx.category, tx.description, tx.source]
        for tx in txs
    ]
    return Report("همه تراکنش‌ها (تومان)", ["تاریخ", "حساب", "نوع", "مبلغ", "دسته", "شرح", "منبع"], rows)


def _font_name():
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            pdfmetrics.registerFont(TTFont("AppFont", path))
            return "AppFont"
    return "Helvetica"


def shape(text):
    """Joins Persian letters and reorders the line right to left for display (PDF and Tk widgets)."""
    return get_display(arabic_reshaper.reshape(str(text)))


def _draw_bars(pdf, bars, top, width, margin, font):
    pdf.setFont(font, 11)
    pdf.drawRightString(width - margin, top, shape("درآمد و هزینه ماهانه (تومان)"))
    y = top - 18
    pdf.setFont(font, 8)
    pdf.setFillColorRGB(0.20, 0.83, 0.60)
    pdf.rect(margin + 8, y - 2, 7, 7, stroke=0, fill=1)
    pdf.drawString(margin + 19, y, shape("درآمد"))
    pdf.setFillColorRGB(0.97, 0.44, 0.44)
    pdf.rect(margin + 63, y - 2, 7, 7, stroke=0, fill=1)
    pdf.drawString(margin + 74, y, shape("هزینه"))
    plot_top, plot_bottom = y - 12, y - 112
    left, right = margin + 38, width - margin
    peak = max((max(income, expense) for _, income, expense in bars), default=1) or 1
    slot = (right - left) / max(len(bars), 1)
    pdf.setStrokeColorRGB(0.82, 0.84, 0.88)
    for step in range(4):
        line_y = plot_top - (plot_top - plot_bottom) * step / 3
        pdf.line(left, line_y, right, line_y)
    for index, (month, income, expense) in enumerate(bars):
        center = left + slot * (index + 0.5)
        bar_width = min(18, slot * 0.24)
        income_height = (plot_top - plot_bottom) * income / peak
        expense_height = (plot_top - plot_bottom) * expense / peak
        pdf.setFillColorRGB(0.20, 0.83, 0.60)
        pdf.rect(center - bar_width - 1, plot_bottom, bar_width, income_height, stroke=0, fill=1)
        pdf.setFillColorRGB(0.97, 0.44, 0.44)
        pdf.rect(center + 1, plot_bottom, bar_width, expense_height, stroke=0, fill=1)
        pdf.setFillColorRGB(0.1, 0.1, 0.1)
        pdf.drawCentredString(center, plot_bottom - 12, month)
    return plot_bottom - 24


def _draw_pie(pdf, slices, top, width, margin, font):
    pdf.setFont(font, 11)
    pdf.drawRightString(width - margin, top, shape("هزینه به تفکیک دسته (تومان)"))
    total = sum(value for _, value in slices) or 1
    center_x, center_y, radius = margin + 90, top - 91, 62
    start = 90
    palette = [
        (0.42, 0.55, 1.0), (0.20, 0.83, 0.60), (0.97, 0.44, 0.44), (0.98, 0.75, 0.14),
        (0.65, 0.52, 0.92), (0.13, 0.82, 0.87), (0.98, 0.57, 0.22), (0.96, 0.45, 0.72),
    ]
    for index, (_name, value) in enumerate(slices):
        sweep = 360 * value / total
        pdf.setFillColorRGB(*palette[index % len(palette)])
        pdf.wedge(center_x - radius, center_y - radius, center_x + radius, center_y + radius,
                  start, sweep, stroke=0, fill=1)
        start += sweep
    pdf.setFont(font, 8)
    for index, (name, value) in enumerate(slices[:9]):
        y = top - 31 - index * 14
        pdf.setFillColorRGB(*palette[index % len(palette)])
        pdf.rect(margin + 180, y - 2, 7, 7, stroke=0, fill=1)
        pdf.setFillColorRGB(0.1, 0.1, 0.1)
        label = f"{name}  {value:,} ({100 * value / total:.0f}%)"
        pdf.drawRightString(width - margin, y, shape(label))
    return top - 160


def _wrap_pdf_line(text, font, size, max_width, max_lines=3):
    words = str(text).split()
    if not words:
        return [""]
    lines, current = [], ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if current and pdfmetrics.stringWidth(shape(candidate), font, size) > max_width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] += "…"
    return lines


def export_pdf(report, path):
    font = _font_name()
    width, height = A4
    margin = 40
    line_height = 15
    pdf = canvas.Canvas(str(path), pagesize=A4)

    def title(text, y):
        pdf.setFont(font, 15)
        pdf.drawRightString(width - margin, y, shape(text))
        return y - 2 * line_height

    y = title(report.title, height - margin)
    if report.bars:
        y = _draw_bars(pdf, report.bars, y, width, margin, font) - 10
    if report.pie:
        y = _draw_pie(pdf, report.pie, y, width, margin, font) - 10

    lines = report.lines()
    pdf.setFont(font, 10)
    for index, line in enumerate(lines):
        wrapped = _wrap_pdf_line(line, font, 10, width - 2 * margin)
        required = len(wrapped) * line_height + 4
        if y - required < margin:
            pdf.showPage()
            y = title(f"{report.title} (ادامه)", height - margin)
            pdf.setFont(font, 10)
            if index > 0:
                header = " | ".join(str(cell) for cell in report.header)
                pdf.drawRightString(width - margin, y, shape(header))
                y -= line_height
        for row_line in wrapped:
            pdf.drawRightString(width - margin, y, shape(row_line))
            y -= line_height
        y -= 4
    pdf.save()
