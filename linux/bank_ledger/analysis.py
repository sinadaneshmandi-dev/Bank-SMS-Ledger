"""Totals, balances and savings figures. The screen, the charts and the reports all read them from here."""

from dataclasses import dataclass
from datetime import date

from .constants import INCOME, REVIEW, TRANSFER


@dataclass
class Savings:
    months: int
    average_income: int
    average_expense: int
    buffer: int
    suggested: int
    note: str


def countable(txs):
    """Movements between a user's own accounts and items awaiting review are not income or expense."""
    return [tx for tx in txs if tx.category not in (TRANSFER, REVIEW)]


def current_month():
    return date.today().strftime("%Y-%m")


def monthly_totals(txs):
    """(month, income, expense) for every month with movements, oldest first."""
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
    """Totals of one kind of movement by category, largest first. A month of None means every month."""
    totals = {}
    for tx in countable(txs):
        if tx.type == kind and (month is None or tx.day[:7] == month):
            totals[tx.category] = totals.get(tx.category, 0) + tx.amount
    return sorted(totals.items(), key=lambda item: item[1], reverse=True)


def percent(part, total):
    return "0%" if total == 0 else f"{100 * part / total:.0f}%"


def savings(txs, month=None):
    """Averages the last three full months, keeps 15% of the average income back, and suggests half of the rest."""
    month = month or current_month()
    full_months = [row for row in monthly_totals(txs) if row[0] < month][-3:]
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
    return Savings(len(full_months), average_income, average_expense, buffer, suggested, note)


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
