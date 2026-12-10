package com.bankledger.app

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.drawIntoCanvas
import androidx.compose.ui.graphics.nativeCanvas
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import java.util.Locale

// Dark palette, shared by every screen so text stays readable and colours mean the same thing everywhere
val BgColor = Color(0xFF0F1420)
val PanelColor = Color(0xFF171D2B)
val CardColor = Color(0xFF1F2739)
val FieldColor = Color(0xFF252E42)
val SelectColor = Color(0xFF34446B)
val TextColor = Color(0xFFE6E9F2)
val MutedColor = Color(0xFF8C96AB)
val AccentColor = Color(0xFF6C8CFF)
val IncomeColor = Color(0xFF34D399)
val ExpenseColor = Color(0xFFF87171)
val BalanceColor = Color(0xFF60A5FA)
val ChartColors = listOf(
    Color(0xFF6C8CFF), Color(0xFF34D399), Color(0xFFF87171), Color(0xFFFBBF24),
    Color(0xFFA78BFA), Color(0xFF22D3EE), Color(0xFFFB923C), Color(0xFFF472B6),
)

private val DarkColors = darkColorScheme(
    primary = AccentColor,
    background = BgColor,
    surface = CardColor,
    onPrimary = Color.White,
    onBackground = TextColor,
    onSurface = TextColor,
)

@Composable
fun LedgerTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = DarkColors, content = content)
}

@Composable
fun SummaryCard(title: String, value: String, color: Color, modifier: Modifier = Modifier) {
    Column(
        modifier.background(CardColor, RoundedCornerShape(14.dp)).padding(14.dp)
    ) {
        Text(title, color = MutedColor, fontSize = 12.sp)
        Text(value, color = color, fontSize = 17.sp, fontWeight = FontWeight.Bold)
    }
}

/** Income against expense for the last six months that have transactions. */
@Composable
fun MonthlyBarChart(txs: List<Tx>, modifier: Modifier = Modifier) {
    val textPaint = remember {
        android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply {
            color = android.graphics.Color.parseColor("#E6E9F2")
            textSize = 30f
            textAlign = android.graphics.Paint.Align.CENTER
        }
    }
    val mutedPaint = remember {
        android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply {
            color = android.graphics.Color.parseColor("#8C96AB")
            textSize = 26f
        }
    }

    val months = remember(txs) {
        val totals = linkedMapOf<String, LongArray>()
        for (tx in txs) {
            val key = Fmt.month(tx.date)
            val pair = totals.getOrPut(key) { LongArray(2) }
            if (tx.type == TxType.INCOME) pair[0] += tx.amount else pair[1] += tx.amount
        }
        totals
    }

    Canvas(modifier.background(CardColor, RoundedCornerShape(14.dp))) {
        val width = size.width
        val height = size.height
        val keys = months.keys.sorted().takeLast(6)
        if (keys.isEmpty()) {
            drawIntoCanvas {
                it.nativeCanvas.drawText("داده‌ای برای نمایش نیست", width / 2, height / 2, textPaint)
            }
            return@Canvas
        }

        val left = 110f
        val right = 20f
        val top = 60f
        val bottom = 34f
        val plotWidth = width - left - right
        val plotHeight = height - top - bottom
        val peak = keys.maxOf { key -> months.getValue(key).max() }.coerceAtLeast(1L)
        val barWidth = plotWidth / keys.size / 3.2f

        for (step in 0..4) {
            val y = top + plotHeight * step / 4f
            drawLine(SelectColor, Offset(left, y), Offset(width - right, y), strokeWidth = 1f)
        }

        keys.forEachIndexed { index, key ->
            val totals = months.getValue(key)
            val center = left + plotWidth * (index + 0.5f) / keys.size
            val incomeHeight = plotHeight * totals[0] / peak
            val expenseHeight = plotHeight * totals[1] / peak
            drawRect(IncomeColor, Offset(center - barWidth, top + plotHeight - incomeHeight), Size(barWidth, incomeHeight))
            drawRect(ExpenseColor, Offset(center, top + plotHeight - expenseHeight), Size(barWidth, expenseHeight))
            drawIntoCanvas {
                it.nativeCanvas.drawText(key, center, height - 10f, textPaint)
            }
        }

        drawIntoCanvas { canvas ->
            canvas.nativeCanvas.drawText("درآمد و هزینه شش ماه اخیر", 16f, 34f, mutedPaint)
            canvas.nativeCanvas.drawText(Fmt.money(peak), 12f, top + 10f, mutedPaint)
            canvas.nativeCanvas.drawText("0", 12f, top + plotHeight, mutedPaint)
        }
    }
}

/** This month's expenses split by category, with a legend beside it. */
@Composable
fun CategoryDonutChart(txs: List<Tx>, modifier: Modifier = Modifier) {
    val labelPaint = remember {
        android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply {
            color = android.graphics.Color.parseColor("#E6E9F2")
            textSize = 26f
        }
    }
    val mutedPaint = remember {
        android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply {
            color = android.graphics.Color.parseColor("#8C96AB")
            textSize = 26f
        }
    }

    val totals = remember(txs) {
        val thisMonth = Fmt.month(System.currentTimeMillis())
        txs.filter { it.type == TxType.EXPENSE && Fmt.month(it.date) == thisMonth }
            .groupBy { it.category }
            .map { (category, list) -> category to list.sumOf { it.amount } }
            .sortedByDescending { it.second }
    }

    Canvas(modifier.background(CardColor, RoundedCornerShape(14.dp))) {
        drawIntoCanvas { it.nativeCanvas.drawText("هزینه این ماه به تفکیک دسته", 16f, 34f, mutedPaint) }
        if (totals.isEmpty()) {
            drawIntoCanvas {
                it.nativeCanvas.drawText("این ماه هزینه‌ای ثبت نشده است", size.width / 2, size.height / 2, labelPaint)
            }
            return@Canvas
        }

        val total = totals.sumOf { it.second }.coerceAtLeast(1)
        val size_ = minOf(size.height - 70f, 220f)
        val left = 40f
        val top = (size.height - size_) / 2
        var start = 0f
        totals.forEachIndexed { index, (_, value) ->
            val sweep = 360f * value / total
            drawArc(
                color = ChartColors[index % ChartColors.size],
                startAngle = start,
                sweepAngle = sweep - 1.5f,
                useCenter = true,
                topLeft = Offset(left, top),
                size = Size(size_, size_),
            )
            start += sweep
        }

        val legendX = left + size_ + 40f
        totals.take(7).forEachIndexed { index, (category, value) ->
            val y = top + 10f + index * 34f
            drawRect(
                color = ChartColors[index % ChartColors.size],
                topLeft = Offset(legendX, y),
                size = Size(14f, 14f),
            )
            drawIntoCanvas { canvas ->
                canvas.nativeCanvas.drawText(category, legendX + 24f, y + 14f, labelPaint)
                val share = 100.0 * value / total
                canvas.nativeCanvas.drawText(String.format(Locale.US, "%.0f%%", share), legendX + 240f, y + 14f, mutedPaint)
            }
        }
    }
}
