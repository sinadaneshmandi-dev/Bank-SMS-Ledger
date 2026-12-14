"""The transaction and report records that the rest of the app passes around."""

from dataclasses import dataclass

from .constants import DEFAULT_ACCOUNT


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
    note: str = ""

    def table(self):
        table = [self.header] + self.rows
        if self.note:
            table.append([self.note] + [""] * (len(self.header) - 1))
        return table

    def lines(self):
        return [
            " | ".join(f"{cell:,}" if isinstance(cell, int) else str(cell) for cell in row)
            for row in self.table()
        ]
