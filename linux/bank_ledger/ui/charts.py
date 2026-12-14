"""The Charts tab, drawn on Tk canvases: income against expense per month, and this month's expenses by category."""

import tkinter as tk
from tkinter import ttk

from .. import analysis
from ..constants import EXPENSE
from .native_text import display_text
from .theme import CARD, CHART_COLORS, EXPENSE_COLOR, INCOME_COLOR, MUTED, SELECT, TEXT


class ChartArea(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent)
        self.txs = []
        self.account = None
        self.bar = tk.Canvas(self, bg=CARD, highlightthickness=0, height=260)
        self.bar.pack(fill="both", expand=True, padx=8, pady=(8, 4))
        self.bar.bind("<Configure>", self._redraw)
        self.pie = tk.Canvas(self, bg=CARD, highlightthickness=0, height=260)
        self.pie.pack(fill="both", expand=True, padx=8, pady=(4, 8))
        self.pie.bind("<Configure>", self._redraw)

    def draw(self, txs, account):
        """Shows the charts for these transactions. The account name only changes the pie's title."""
        self.txs = txs
        self.account = account
        self._redraw()

    def _redraw(self, _event=None):
        # Runs again when a canvas gets its real size, since the tab may be hidden at first
        self._draw_bars()
        self._draw_pie()

    def _draw_bars(self):
        canvas = self.bar
        canvas.delete("all")
        width = max(canvas.winfo_width(), 420)
        height = max(canvas.winfo_height(), 200)
        canvas.create_text(width - 12, 14, text=display_text("درآمد و هزینه شش ماه اخیر (تومان)"), fill=TEXT, anchor="ne")

        months = analysis.monthly_totals(self.txs)[-6:]
        if not months:
            canvas.create_text(width / 2, height / 2, text=display_text("داده‌ای برای نمایش نیست"), fill=MUTED)
            return
        peak = max(max(income, expense) for _, income, expense in months) or 1
        left, right, top, bottom = 70, 20, 50, 34
        plot_width = width - left - right
        plot_height = height - top - bottom
        bar_width = plot_width / len(months) / 3
        for step in range(5):
            y = top + plot_height * step / 4
            canvas.create_line(left, y, width - right, y, fill=SELECT)
            canvas.create_text(left - 8, y, text=display_text(f"{int(peak * (4 - step) / 4):,}"), fill=MUTED, anchor="e")
        for index, (month, income, expense) in enumerate(months):
            center = left + plot_width * (index + 0.5) / len(months)
            for offset, value, color in [(-bar_width / 2, income, INCOME_COLOR), (bar_width / 2, expense, EXPENSE_COLOR)]:
                bar_height = plot_height * value / peak
                x = center + offset - bar_width / 2
                canvas.create_rectangle(x, top + plot_height - bar_height, x + bar_width, top + plot_height,
                                        fill=color, outline="")
            canvas.create_text(center, height - 15, text=display_text(month), fill=MUTED)
        canvas.create_text(left, height - 15, text=display_text("درآمد"), fill=INCOME_COLOR, anchor="w")
        canvas.create_text(left + 60, height - 15, text=display_text("هزینه"), fill=EXPENSE_COLOR, anchor="w")

    def _draw_pie(self):
        canvas = self.pie
        canvas.delete("all")
        width = max(canvas.winfo_width(), 420)
        height = max(canvas.winfo_height(), 200)
        title = "هزینه این ماه به تفکیک دسته (تومان)"
        if self.account:
            title = f"هزینه این ماه - {self.account} (تومان)"
        canvas.create_text(width - 12, 14, text=display_text(title), fill=TEXT, anchor="ne")

        ranked = analysis.category_totals(self.txs, analysis.current_month(), EXPENSE)
        if not ranked:
            canvas.create_text(width / 2, height / 2, text=display_text("این ماه هزینه‌ای ثبت نشده است"), fill=MUTED)
            return
        total = sum(value for _, value in ranked)
        size = min(height - 60, 190)
        x0, y0 = 40, (height - size) / 2
        bounds = (x0, y0, x0 + size, y0 + size)
        start = 90
        for index, (_, value) in enumerate(ranked):
            color = CHART_COLORS[index % len(CHART_COLORS)]
            if len(ranked) == 1:
                canvas.create_oval(*bounds, fill=color, outline=CARD)
            else:
                extent = -360 * value / total
                canvas.create_arc(*bounds, start=start, extent=extent, fill=color, outline=CARD)
                start += extent

        legend_x = x0 + size + 40
        for index, (category, value) in enumerate(ranked[:8]):
            y = y0 + 10 + index * 24
            canvas.create_rectangle(legend_x, y, legend_x + 12, y + 12,
                                    fill=CHART_COLORS[index % len(CHART_COLORS)], outline="")
            share = value / total * 100
            canvas.create_text(legend_x + 20, y + 6, text=display_text(category), fill=TEXT, anchor="w")
            canvas.create_text(legend_x + 170, y + 6, text=display_text(f"{value:,} تومان"), fill=TEXT, anchor="w")
            canvas.create_text(legend_x + 330, y + 6, text=f"{share:.0f}%", fill=MUTED, anchor="w")
