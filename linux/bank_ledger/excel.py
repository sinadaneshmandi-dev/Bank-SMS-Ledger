"""Excel files: importing transactions from a sheet, and exporting a report with its chart data."""

from datetime import date, datetime

from openpyxl import Workbook, load_workbook

from .classify import guess_category
from .constants import DEFAULT_ACCOUNT, EXPENSE, INCOME, SOURCE_EXCEL
from .models import Tx
from .text import normalize_digits, to_amount


def import_xlsx(ledger, path, account=None):
    """Reads the first sheet: date, type, amount, category, description. The first row is a header. Returns rows added."""
    sheet = load_workbook(path, data_only=True).worksheets[0]
    added = 0
    for row in list(sheet.iter_rows(values_only=True))[1:]:
        parsed = _row_to_tx(row, account)
        if parsed and ledger.insert(*parsed):
            added += 1
    return added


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


def excel_sheets(report):
    """The report's table, then one sheet for each chart that the report has."""
    sheets = [("Report", report.table())]
    if report.pie:
        sheets.append(("هزینه‌ها", [["دسته", "مبلغ (تومان)"]] + [[name, amount] for name, amount in report.pie]))
    if report.income_pie:
        sheets.append(("درآمدها", [["دسته", "مبلغ (تومان)"]] + [[name, amount] for name, amount in report.income_pie]))
    if report.bars:
        sheets.append(("ماهانه", [["ماه", "درآمد (تومان)", "هزینه (تومان)"]] + [list(row) for row in report.bars]))
    return sheets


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
