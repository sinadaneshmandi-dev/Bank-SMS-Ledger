"""PDF reports: an A4 page with the bar and pie charts when the report has them, then the table, paginated."""

import os

from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from .constants import FONT_CANDIDATES
from .text import shape

INCOME_RGB = (0.20, 0.83, 0.60)
EXPENSE_RGB = (0.97, 0.44, 0.44)
INK = (0.1, 0.1, 0.1)
GRID = (0.82, 0.84, 0.88)
PALETTE = [
    (0.42, 0.55, 1.0), INCOME_RGB, EXPENSE_RGB, (0.98, 0.75, 0.14),
    (0.65, 0.52, 0.92), (0.13, 0.82, 0.87), (0.98, 0.57, 0.22), (0.96, 0.45, 0.72),
]


def export_pdf(report, path):
    font = _register_font()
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

    pdf.setFont(font, 10)
    for index, line in enumerate(report.lines()):
        wrapped = _wrap_line(line, font, 10, width - 2 * margin)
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


def _register_font():
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            pdfmetrics.registerFont(TTFont("AppFont", str(path)))
            return "AppFont"
    return "Helvetica"


def _draw_bars(pdf, bars, top, width, margin, font):
    pdf.setFont(font, 11)
    pdf.drawRightString(width - margin, top, shape("درآمد و هزینه ماهانه (تومان)"))
    y = top - 18
    pdf.setFont(font, 8)
    pdf.setFillColorRGB(*INCOME_RGB)
    pdf.rect(margin + 8, y - 2, 7, 7, stroke=0, fill=1)
    pdf.drawString(margin + 19, y, shape("درآمد"))
    pdf.setFillColorRGB(*EXPENSE_RGB)
    pdf.rect(margin + 63, y - 2, 7, 7, stroke=0, fill=1)
    pdf.drawString(margin + 74, y, shape("هزینه"))
    plot_top, plot_bottom = y - 12, y - 112
    left, right = margin + 38, width - margin
    peak = max((max(income, expense) for _, income, expense in bars), default=1) or 1
    slot = (right - left) / max(len(bars), 1)
    pdf.setStrokeColorRGB(*GRID)
    for step in range(4):
        line_y = plot_top - (plot_top - plot_bottom) * step / 3
        pdf.line(left, line_y, right, line_y)
    for index, (month, income, expense) in enumerate(bars):
        center = left + slot * (index + 0.5)
        bar_width = min(18, slot * 0.24)
        income_height = (plot_top - plot_bottom) * income / peak
        expense_height = (plot_top - plot_bottom) * expense / peak
        pdf.setFillColorRGB(*INCOME_RGB)
        pdf.rect(center - bar_width - 1, plot_bottom, bar_width, income_height, stroke=0, fill=1)
        pdf.setFillColorRGB(*EXPENSE_RGB)
        pdf.rect(center + 1, plot_bottom, bar_width, expense_height, stroke=0, fill=1)
        pdf.setFillColorRGB(*INK)
        pdf.drawCentredString(center, plot_bottom - 12, month)
    return plot_bottom - 24


def _draw_pie(pdf, slices, top, width, margin, font):
    pdf.setFont(font, 11)
    pdf.drawRightString(width - margin, top, shape("هزینه به تفکیک دسته (تومان)"))
    total = sum(value for _, value in slices) or 1
    center_x, center_y, radius = margin + 90, top - 91, 62
    start = 90
    for index, (_name, value) in enumerate(slices):
        sweep = 360 * value / total
        pdf.setFillColorRGB(*PALETTE[index % len(PALETTE)])
        pdf.wedge(center_x - radius, center_y - radius, center_x + radius, center_y + radius,
                  start, sweep, stroke=0, fill=1)
        start += sweep
    pdf.setFont(font, 8)
    for index, (name, value) in enumerate(slices[:9]):
        y = top - 31 - index * 14
        pdf.setFillColorRGB(*PALETTE[index % len(PALETTE)])
        pdf.rect(margin + 180, y - 2, 7, 7, stroke=0, fill=1)
        pdf.setFillColorRGB(*INK)
        label = f"{name}  {value:,} ({100 * value / total:.0f}%)"
        pdf.drawRightString(width - margin, y, shape(label))
    return top - 160


def _wrap_line(text, font, size, max_width, max_lines=3):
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
