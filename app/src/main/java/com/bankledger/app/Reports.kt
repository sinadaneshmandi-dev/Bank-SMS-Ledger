package com.bankledger.app

import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** A report: a title, a header row and data rows. It is shown on screen and exported as PDF or Excel. */
data class Report(val title: String, val header: List<String>, val rows: List<List<Any>>) {
    fun table(): List<List<Any>> = listOf<List<Any>>(header) + rows

    fun lines(): List<String> = table().map { row ->
        row.joinToString("   |   ") { cell -> if (cell is Long) Fmt.money(cell) else cell.toString() }
    }
}

object Fmt {
    fun money(v: Long): String = String.format(Locale.US, "%,d", v)
    fun date(ms: Long): String = SimpleDateFormat("yyyy-MM-dd", Locale.US).format(Date(ms))
    fun month(ms: Long): String = SimpleDateFormat("yyyy-MM", Locale.US).format(Date(ms))
}

object Reports {
    fun monthly(txs: List<Tx>): Report {
        val byMonth = txs.groupBy { Fmt.month(it.date) }.toSortedMap(reverseOrder())
        val rows = byMonth.map { (month, list) ->
            val income = list.filter { it.type == TxType.INCOME }.sumOf { it.amount }
            val expense = list.filter { it.type == TxType.EXPENSE }.sumOf { it.amount }
            listOf(month, income, expense, income - expense)
        }
        return Report("گزارش ماهانه", listOf("ماه", "درآمد", "هزینه", "مانده"), rows)
    }

    fun byCategory(txs: List<Tx>, month: String): Report {
        val totals = txs
            .filter { it.type == TxType.EXPENSE && Fmt.month(it.date) == month }
            .groupBy { it.category }
            .map { (category, list) -> category to list.sumOf { it.amount } }
            .sortedByDescending { it.second }
        return Report(
            "هزینه به تفکیک دسته - $month",
            listOf("دسته", "مبلغ"),
            totals.map { (category, sum) -> listOf(category, sum) }
        )
    }

    fun all(txs: List<Tx>): Report = Report(
        "همه تراکنش‌ها",
        listOf("تاریخ", "حساب", "نوع", "مبلغ", "دسته", "شرح", "منبع"),
        txs.map {
            listOf(
                Fmt.date(it.date),
                it.account,
                if (it.type == TxType.INCOME) "درآمد" else "هزینه",
                it.amount,
                it.category,
                it.description,
                it.source,
            )
        }
    )
}
