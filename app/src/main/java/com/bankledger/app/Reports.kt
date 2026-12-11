package com.bankledger.app

import java.text.ParseException
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * A report: a title, a header row and data rows. The pie and the bars are drawn into the PDF when present,
 * and written as their own sheets in Excel.
 */
data class Report(
    val title: String,
    val header: List<String>,
    val rows: List<List<Any>>,
    val pie: List<Pair<String, Long>> = emptyList(),
    val bars: List<Triple<String, Long, Long>> = emptyList(),
) {
    fun table(): List<List<Any>> = listOf<List<Any>>(header) + rows

    fun lines(): List<String> = table().map { row ->
        row.joinToString("   |   ") { cell -> if (cell is Long) Fmt.money(cell) else cell.toString() }
    }
}

object Fmt {
    fun money(v: Long): String = String.format(Locale.US, "%,d", v)
    fun date(ms: Long): String = SimpleDateFormat("yyyy-MM-dd", Locale.US).format(Date(ms))
    fun month(ms: Long): String = SimpleDateFormat("yyyy-MM", Locale.US).format(Date(ms))

    /** Reads a yyyy-MM-dd date typed by the user, or returns null. */
    fun parseDay(text: String): Long? = try {
        SimpleDateFormat("yyyy-MM-dd", Locale.US).apply { isLenient = false }.parse(text.trim())?.time
    } catch (e: ParseException) {
        null
    }
}

object Reports {
    fun percent(part: Long, total: Long): String =
        if (total == 0L) "0%" else String.format(Locale.US, "%.0f%%", 100.0 * part / total)

    private fun monthlyBars(txs: List<Tx>): List<Triple<String, Long, Long>> =
        Analysis.monthly(txs).takeLast(6).map { Triple(it.month, it.income, it.expense) }

    fun monthly(txs: List<Tx>): Report {
        val months = Analysis.monthly(txs)
        val rows: List<List<Any>> = months.asReversed().map { listOf(it.month, it.income, it.expense, it.income - it.expense) }
        return Report(
            "گزارش ماهانه (تومان)",
            listOf("ماه", "درآمد", "هزینه", "مانده"),
            rows,
            bars = monthlyBars(txs),
        )
    }

    fun byCategory(txs: List<Tx>, month: String): Report {
        val totals = Analysis.expenseByCategory(txs, month)
        val total = totals.sumOf { it.second }
        val rows: List<List<Any>> = totals.map { (category, sum) -> listOf(category, sum, percent(sum, total)) }
        return Report(
            "هزینه به تفکیک دسته - $month (تومان)",
            listOf("دسته", "مبلغ", "درصد"),
            rows,
            pie = totals,
        )
    }

    fun all(txs: List<Tx>): Report {
        val rows: List<List<Any>> = txs.map { tx ->
            listOf(
                Fmt.date(tx.date),
                tx.account,
                if (tx.type == TxType.INCOME) "درآمد" else "هزینه",
                tx.amount,
                tx.category,
                tx.description,
                tx.source,
            )
        }
        return Report("همه تراکنش‌ها (تومان)", listOf("تاریخ", "حساب", "نوع", "مبلغ", "دسته", "شرح", "منبع"), rows)
    }

    /** The savings advice, this month's expenses by category, and the monthly bars. */
    fun savings(txs: List<Tx>): Report {
        val advice = Analysis.savings(txs)
        val rows: List<List<Any>> = listOf(
            listOf("میانگین درآمد ماهانه", advice.avgIncome),
            listOf("میانگین هزینه ماهانه", advice.avgExpense),
            listOf("حاشیه‌ی امن (۱۵٪ درآمد)", advice.buffer),
            listOf("پیشنهاد پس‌انداز ماهانه", advice.suggested),
            listOf(advice.note, ""),
        )
        return Report(
            "گزارش پس‌انداز (تومان)",
            listOf("شرح", "مبلغ"),
            rows,
            pie = Analysis.expenseByCategory(txs, Fmt.month(System.currentTimeMillis())),
            bars = monthlyBars(txs),
        )
    }

    /** The sheets written to Excel: the table, then the chart data when the report has any. */
    fun excelSheets(report: Report): List<Pair<String, List<List<Any>>>> = buildList<Pair<String, List<List<Any>>>> {
        add("Report" to report.table())
        if (report.pie.isNotEmpty()) {
            val rows: List<List<Any>> = listOf<List<Any>>(listOf("دسته", "مبلغ (تومان)")) +
                report.pie.map { listOf<Any>(it.first, it.second) }
            add("Categories" to rows)
        }
        if (report.bars.isNotEmpty()) {
            val rows: List<List<Any>> = listOf<List<Any>>(listOf("ماه", "درآمد (تومان)", "هزینه (تومان)")) +
                report.bars.map { listOf<Any>(it.first, it.second, it.third) }
            add("Monthly" to rows)
        }
    }
}
