"""Bank statement PDFs (Pasargad layout). Rows are found by their dates, times and numbers, not by Persian text."""

import itertools
import re
from dataclasses import dataclass

from .constants import EXPENSE, INCOME, OTHER, SOURCE_PDF
from .jalali import jalali_text_to_iso
from .logs import logger as log
from .models import Tx
from .text import normalize_digits, to_amount

PDF_AMOUNT = r"(?:\d{1,3}(?:,\d{3})+|0)"
PDF_FOUR_AMOUNTS = re.compile(rf"(?<![\d,]){PDF_AMOUNT}\s+{PDF_AMOUNT}\s+{PDF_AMOUNT}\s+{PDF_AMOUNT}(?![\d,])")
# Most rows print time, date, document number and transaction number in that order
PDF_TIMED_ROW = re.compile(r"(\d{2}:\d{2}:\d{2})\s+(1\d{3}/\d{2}/\d{2})\s+(\d{6,})\s+(\d{6,})")
# Fee rows print transaction number, document number, date and time in that order
PDF_REVERSED_ROW = re.compile(r"(\d{6,})\s+(\d{6,})\s+(1\d{3}/\d{2}/\d{2})\s+(\d{2}:\d{2}:\d{2})")
INVISIBLE_MARKS = re.compile(r"[\u200c-\u200f\u202a-\u202e\u2066-\u2069]")


@dataclass
class StatementRow:
    tx_id: str
    day: str | None  # YYYY-MM-DD
    options: list  # every (balance before, withdrawal, deposit, balance after) that adds up
    solved: tuple | None = None  # the reading the balance chain chose


def import_statement_pdf(ledger, path, account):
    """Stores the statement's movements in one account. Returns added, duplicates, skipped and balance breaks."""
    rows, breaks = parse_statement_pdf(path)
    added = duplicates = skipped = 0
    # The statement lists newest first; insert oldest first so ids follow the order of movements
    for row in reversed(rows):
        if row.solved is None or row.day is None:
            skipped += 1
            continue
        _before, withdraw, deposit, after = row.solved
        kind, amount = (EXPENSE, withdraw) if withdraw else (INCOME, deposit)
        if amount == 0:
            skipped += 1
            continue
        tx = Tx(0, row.day, amount // 10, kind, OTHER, f"تراکنش {row.tx_id}", SOURCE_PDF, after // 10, account)
        if ledger.insert(tx, f"pdf:{row.tx_id}"):
            added += 1
        else:
            duplicates += 1
    log.info("statement import: %s added, %s duplicates, %s skipped, %s balance breaks",
             added, duplicates, skipped, breaks)
    return added, duplicates, skipped, breaks


def parse_statement_pdf(path):
    """Reads a statement and returns its rows, newest first, and the number of places the balance chain breaks."""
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
        rows.append(StatementRow(tx_id, iso_day, options))
    breaks = _resolve_chain(rows)
    return rows, breaks


def _candidate_balances(values):
    """Every reading of four printed amounts that adds up. Two readings can add up at once, so the chain decides."""
    found = []
    for before, withdraw, deposit, after in itertools.permutations(values):
        if before - withdraw + deposit == after and (withdraw == 0 or deposit == 0):
            reading = (before, withdraw, deposit, after)
            if reading not in found:
                found.append(reading)
    return found


def _resolve_chain(rows):
    """Picks one reading per row. Rows are newest first; the chain runs from the oldest row to the newest.

    A row's balance before must equal the balance after of the row before it. Where the chain cannot decide,
    the first reading is used. Returns how many places the chain breaks.
    """
    breaks = 0
    expected = None
    ordered = list(reversed(rows))
    for index, row in enumerate(ordered):
        if not row.options:
            row.solved = None
            expected = None
            continue
        chosen = None
        if expected is not None:
            chosen = next((opt for opt in row.options if opt[0] == expected), None)
            if chosen is None:
                breaks += 1
        if chosen is None:
            chosen = row.options[0]
            if len(row.options) > 1 and index + 1 < len(ordered) and ordered[index + 1].options:
                newer_befores = {opt[0] for opt in ordered[index + 1].options}
                chosen = next((opt for opt in row.options if opt[3] in newer_befores), chosen)
        row.solved = chosen
        expected = chosen[3]
    return breaks
