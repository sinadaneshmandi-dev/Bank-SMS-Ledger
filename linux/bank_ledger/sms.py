"""Reads bank SMS messages into transactions. Amounts are stored in toman; bank figures are usually in rial."""

import hashlib
import re
from datetime import date

from .classify import guess_category
from .constants import DEFAULT_ACCOUNT, EXPENSE, EXPENSE_WORDS, INCOME, INCOME_WORDS, KNOWN_BANKS, SOURCE_SMS
from .jalali import jalali_text_to_iso
from .logs import logger as log
from .models import Tx
from .text import normalize_text

SMS_SEPARATOR = re.compile(r"^\s*---\s*$", re.MULTILINE)
# A number, an optional "هزار", and an optional currency word. Group 1 is the number, 2 "هزار", 3 the currency.
NUMBER_WITH_UNIT = re.compile(r"(?<![\d/.])(\d{1,3}(?:[,٬]\d{3})+|\d+)(?![\d/:])\s*(هزار\s*)?(ریال|تومان|تومن)?")
LABELED_AMOUNT = re.compile(r"(?:مبلغ|amount)(?:\s+تراکنش)?\s*[:：]?\s*" + NUMBER_WITH_UNIT.pattern, re.IGNORECASE)
BALANCE = re.compile(r"(?:موجودی|مانده)(?:\s+حساب)?\s*[:：]?\s*" + NUMBER_WITH_UNIT.pattern)
DATE_OR_TIME = re.compile(r"\d{4}/\d{1,2}/\d{1,2}|\d{1,2}:\d{2}(?::\d{2})?")
BANK_NAME = re.compile(
    r"بانک\s+(?:قرض\s*الحسنه\s+)?("
    + "|".join(re.escape(name) for name in sorted(KNOWN_BANKS, key=len, reverse=True))
    + r")(?![\u0600-\u06ff])"
)


def parse_sms(body, day, account=None, ignored_words=()):
    """Returns (transaction, dedupe key) for a bank message, or None.

    `day` is the date used when the message has no Jalali date. `account` files the transaction, else the bank does.
    """
    text = normalize_text(body)
    lower = text.casefold()
    ignored = next((word for word in ignored_words if normalize_text(word).casefold() in lower), None)
    if ignored:
        return _skip(body, f"ignored word {ignored!r}")
    kind = _movement_kind(lower)
    if kind is None:
        return _skip(body, "no debit or credit keyword")
    bank = detect_bank(text)
    balance = find_balance(text)
    if bank is None and balance is None:
        return _skip(body, "not recognized as a bank message")
    amount = find_amount(text)
    if amount is None or amount <= 0:
        return _skip(body, "no reliable amount")
    tx = Tx(
        0,
        jalali_text_to_iso(text) or day,
        amount,
        kind,
        guess_category(text, kind),
        body.strip()[:200],
        SOURCE_SMS,
        balance,
        account or bank or DEFAULT_ACCOUNT,
    )
    key = "sms:" + hashlib.sha256(body.encode("utf-8")).hexdigest()
    return tx, key


def import_pasted_sms(ledger, text, account=None):
    """Stores every bank message in the pasted text, separated by lines of ---. Returns how many were added."""
    today = date.today().isoformat()
    ignored = ledger.ignored_words()
    added = 0
    for body in SMS_SEPARATOR.split(text):
        if not body.strip():
            continue
        parsed = parse_sms(body.strip(), today, account, ignored)
        if parsed and ledger.insert(*parsed):
            added += 1
        elif parsed:
            log.debug("sms already stored: %s", body.strip()[:60])
    log.info("sms import: %s rows added", added)
    return added


def detect_bank(text):
    """The bank named in a normalized SMS, for example 'بانک شهر'. Only the known bank names count."""
    match = BANK_NAME.search(text)
    return f"بانک {match.group(1)}" if match else None


def find_balance(text):
    """The account balance printed in the SMS (موجودی or مانده), in toman, or None."""
    match = BALANCE.search(DATE_OR_TIME.sub(" ", text))
    return _amount_toman(match) if match else None


def find_amount(text):
    """Uses an explicit amount label or a currency unit. Unrelated reference numbers are never guessed."""
    cleaned = DATE_OR_TIME.sub(" ", text)
    labeled = LABELED_AMOUNT.search(cleaned)
    if labeled:
        amount = _amount_toman(labeled)
        if amount is not None:
            return amount
    for match in NUMBER_WITH_UNIT.finditer(cleaned):
        if match.group(3):
            amount = _amount_toman(match)
            if amount is not None:
                return amount
    return None


def _skip(body, reason):
    log.debug("sms skipped, %s: %s", reason, body.strip()[:80])
    return None


def _movement_kind(lower):
    if any(word in lower for word in EXPENSE_WORDS):
        return EXPENSE
    if any(word in lower for word in INCOME_WORDS):
        return INCOME
    return None


def _amount_toman(match):
    """Turns one figure into toman. Rial is the banks' usual unit, so a figure without a toman unit is divided by ten."""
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
