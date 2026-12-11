package com.bankledger.app

import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RectF
import android.graphics.pdf.PdfDocument
import android.text.Layout
import android.text.StaticLayout
import android.text.TextDirectionHeuristics
import android.text.TextPaint
import android.text.TextUtils
import java.io.OutputStream
import java.util.Locale
import kotlin.math.max

/** Writes an A4 report with shaped Persian text, charts when present, and a paginated table. */
object PdfExport {
    private const val PAGE_WIDTH = 595
    private const val PAGE_HEIGHT = 842
    private const val MARGIN = 40f
    private const val LINE_HEIGHT = 18f
    private val palette = listOf("#6C8CFF", "#34D399", "#F87171", "#FBBF24", "#A78BFA", "#22D3EE", "#FB923C", "#F472B6")
        .map { Color.parseColor(it) }

    fun write(report: Report, out: OutputStream) {
        val doc = PdfDocument()
        try {
            val body = Paint(Paint.ANTI_ALIAS_FLAG).apply { textSize = 11f }
            val heading = Paint(body).apply { textSize = 16f; isFakeBoldText = true }
            val small = Paint(body).apply { textSize = 9f }
            val contentWidth = PAGE_WIDTH - 2 * MARGIN

            var pageNumber = 1
            var page = startPage(doc, pageNumber)
            var canvas = page.canvas
            var y = MARGIN + 20f
            drawRtl(canvas, report.title, PAGE_WIDTH - MARGIN, y, heading, contentWidth, 1)
            y += 2 * LINE_HEIGHT

            if (report.bars.isNotEmpty()) {
                drawBars(canvas, RectF(MARGIN, y, PAGE_WIDTH - MARGIN, y + 220f), report.bars, body, small)
                y += 240f
            }
            if (report.pie.isNotEmpty()) {
                drawPie(canvas, RectF(MARGIN, y, PAGE_WIDTH - MARGIN, y + 230f), report.pie, body, small)
                y += 250f
            }

            val lines = report.lines()
            lines.forEachIndexed { index, line ->
                val layout = layout(line, body, contentWidth, 2)
                val height = max(LINE_HEIGHT, layout.height.toFloat()) + 4f
                if (y + height > PAGE_HEIGHT - MARGIN) {
                    doc.finishPage(page)
                    pageNumber++
                    page = startPage(doc, pageNumber)
                    canvas = page.canvas
                    y = MARGIN + 20f
                    drawRtl(canvas, "${report.title} (ادامه)", PAGE_WIDTH - MARGIN, y, heading, contentWidth, 1)
                    y += 2 * LINE_HEIGHT
                    if (index > 0) {
                        drawRtl(canvas, report.header.joinToString("   |   "), PAGE_WIDTH - MARGIN, y, body, contentWidth, 2)
                        y += LINE_HEIGHT
                    }
                }
                drawLayout(canvas, layout, MARGIN, y)
                y += height
            }

            doc.finishPage(page)
            doc.writeTo(out)
        } finally {
            doc.close()
        }
    }

    private fun drawBars(
        canvas: Canvas,
        area: RectF,
        bars: List<Triple<String, Long, Long>>,
        text: Paint,
        small: Paint,
    ) {
        val fill = Paint(Paint.ANTI_ALIAS_FLAG)
        drawRtl(canvas, "درآمد و هزینه ماهانه (تومان)", area.right, area.top, text, area.width(), 1)
        fill.color = Color.parseColor("#34D399")
        canvas.drawRect(area.left + 8f, area.top + 20f, area.left + 17f, area.top + 29f, fill)
        drawRtl(canvas, "درآمد", area.left + 70f, area.top + 17f, small, 48f, 1)
        fill.color = Color.parseColor("#F87171")
        canvas.drawRect(area.left + 92f, area.top + 20f, area.left + 101f, area.top + 29f, fill)
        drawRtl(canvas, "هزینه", area.left + 154f, area.top + 17f, small, 48f, 1)

        val top = area.top + 38f
        val bottom = area.bottom - 28f
        val peak = bars.maxOf { maxOf(it.second, it.third) }.coerceAtLeast(1L)
        val slot = area.width() / bars.size
        val barWidth = slot / 3.2f
        val grid = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.rgb(55, 65, 81); strokeWidth = 0.7f }
        for (step in 0..3) {
            val lineY = top + (bottom - top) * step / 3f
            canvas.drawLine(area.left, lineY, area.right, lineY, grid)
        }
        val monthPaint = Paint(small).apply { textAlign = Paint.Align.CENTER }
        bars.forEachIndexed { index, (month, income, expense) ->
            val center = area.left + slot * (index + 0.5f)
            val incomeHeight = (bottom - top) * income.toDouble().div(peak).toFloat()
            val expenseHeight = (bottom - top) * expense.toDouble().div(peak).toFloat()
            fill.color = Color.parseColor("#34D399")
            canvas.drawRect(center - barWidth - 2f, bottom - incomeHeight, center - 2f, bottom, fill)
            fill.color = Color.parseColor("#F87171")
            canvas.drawRect(center + 2f, bottom - expenseHeight, center + barWidth + 2f, bottom, fill)
            canvas.drawText(month, center, bottom + 13f, monthPaint)
        }
    }

    private fun drawPie(canvas: Canvas, area: RectF, slices: List<Pair<String, Long>>, text: Paint, small: Paint) {
        drawRtl(canvas, "هزینه به تفکیک دسته (تومان)", area.right, area.top, text, area.width(), 1)
        val total = slices.sumOf { it.second }.coerceAtLeast(1L)
        val diameter = minOf(area.height() - 38f, 180f)
        val circle = RectF(area.left, area.top + 32f, area.left + diameter, area.top + 32f + diameter)
        val fill = Paint(Paint.ANTI_ALIAS_FLAG)
        var start = -90f
        slices.forEachIndexed { index, (_, value) ->
            val sweep = 360f * value.toDouble().div(total).toFloat()
            fill.color = palette[index % palette.size]
            canvas.drawArc(circle, start, sweep, true, fill)
            start += sweep
        }

        val legendX = circle.right + 24f
        var legendY = area.top + 43f
        slices.take(10).forEachIndexed { index, (name, value) ->
            fill.color = palette[index % palette.size]
            canvas.drawRect(legendX, legendY - 9f, legendX + 9f, legendY, fill)
            val share = 100.0 * value / total
            val label = String.format(Locale.US, "%s  %s  (%.0f%%)", name, Fmt.money(value), share)
            drawRtl(canvas, label, area.right, legendY - 12f, small, area.right - legendX - 13f, 1)
            legendY += 18f
        }
    }

    private fun drawRtl(canvas: Canvas, text: String, right: Float, top: Float, paint: Paint, width: Float, maxLines: Int) {
        drawLayout(canvas, layout(text, paint, width, maxLines), right - width, top)
    }

    private fun layout(text: String, paint: Paint, width: Float, maxLines: Int): StaticLayout {
        val textPaint = TextPaint(paint)
        return StaticLayout.Builder.obtain(text, 0, text.length, textPaint, width.toInt().coerceAtLeast(1))
            .setAlignment(Layout.Alignment.ALIGN_OPPOSITE)
            .setTextDirection(TextDirectionHeuristics.FIRSTSTRONG_RTL)
            .setIncludePad(false)
            .setMaxLines(maxLines)
            .setEllipsize(TextUtils.TruncateAt.END)
            .build()
    }

    private fun drawLayout(canvas: Canvas, layout: StaticLayout, x: Float, y: Float) {
        canvas.save()
        canvas.translate(x, y)
        layout.draw(canvas)
        canvas.restore()
    }

    private fun startPage(doc: PdfDocument, number: Int): PdfDocument.Page =
        doc.startPage(PdfDocument.PageInfo.Builder(PAGE_WIDTH, PAGE_HEIGHT, number).create())
}
