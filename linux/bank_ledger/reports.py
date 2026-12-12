"""The reports shown on screen and exported: savings, monthly totals, categories and every transaction."""

from . import analysis
from .constants import EXPENSE, INCOME
from .models import Report


def monthly_report(txs):
    months = analysis.monthly_totals(txs)
    rows = [[month, income, expense, income - expense] for month, income, expense in reversed(months)]
    return Report(
        "گزارش ماهانه (تومان)", ["ماه", "درآمد", "هزینه", "مانده"], rows,
        bars=[tuple(row) for row in months[-6:]],
    )


def category_report(txs, month):
    expenses = analysis.category_totals(txs, month, EXPENSE)
    incomes = analysis.category_totals(txs, month, INCOME)
    expense_total = sum(value for _, value in expenses)
    income_total = sum(value for _, value in incomes)
    rows = [["هزینه", name, value, analysis.percent(value, expense_total)] for name, value in expenses]
    rows += [["درآمد", name, value, analysis.percent(value, income_total)] for name, value in incomes]
    return Report(
        f"درآمد و هزینه به تفکیک دسته - {month} (تومان)",
        ["نوع", "دسته", "مبلغ", "درصد"], rows, pie=expenses, income_pie=incomes,
    )


def savings_report(txs):
    figures = analysis.savings(txs)
    rows = [
        ["میانگین درآمد ماهانه", figures.average_income],
        ["میانگین هزینه ماهانه", figures.average_expense],
        ["حاشیه امن (۱۵٪ درآمد)", figures.buffer],
        ["پیشنهاد پس‌انداز ماهانه", figures.suggested],
        [figures.note, ""],
    ]
    return Report(
        "برآورد پس‌انداز (تومان)", ["شرح", "مبلغ"], rows,
        pie=analysis.category_totals(txs, analysis.current_month(), EXPENSE),
        bars=[tuple(row) for row in analysis.monthly_totals(txs)[-6:]],
    )


def all_report(txs):
    rows = [
        [tx.day, tx.account, "درآمد" if tx.type == INCOME else "هزینه", tx.amount, tx.category, tx.description, tx.source]
        for tx in txs
    ]
    return Report("همه تراکنش‌ها (تومان)", ["تاریخ", "حساب", "نوع", "مبلغ", "دسته", "شرح", "منبع"], rows)
