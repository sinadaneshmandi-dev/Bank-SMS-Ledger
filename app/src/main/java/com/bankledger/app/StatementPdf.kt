package com.bankledger.app

import android.content.Context
import android.net.Uri
import com.tom_roush.pdfbox.android.PDFBoxResourceLoader
import com.tom_roush.pdfbox.pdmodel.PDDocument
import com.tom_roush.pdfbox.text.PDFTextStripper

/**
 * Reads a bank statement PDF (Pasargad layout) and stores its movements.
 * Rows are found by their dates, times and numbers, the same rules as the Linux version.
 */
object StatementPdf {
    private const val AMOUNT = """(?:\d{1,3}(?:,\d{3})+|0)"""
    private val fourAmounts = Regex("""(?<![\d,])$AMOUNT\s+$AMOUNT\s+$AMOUNT\s+$AMOUNT(?![\d,])""")
    private val timedRow = Regex("""(\d{2}:\d{2}:\d{2})\s+(1\d{3}/\d{2}/\d{2})\s+(\d{6,})\s+(\d{6,})""")
    private val reversedRow = Regex("""(\d{6,})\s+(\d{6,})\s+(1\d{3}/\d{2}/\d{2})\s+(\d{2}:\d{2}:\d{2})""")
    private val invisibleMarks = Regex("""[\u200c-\u200f\u202a-\u202e\u2066-\u2069]""")

    /** One statement row: its transaction number, its day as YYYY-MM-DD, and the balance readings that add up. */
    private class Row(val txId: String, val day: String?, val options: List<LongArray>) {
        var solved: LongArray? = null
    }

    class Result(val added: Int, val duplicates: Int, val skipped: Int, val breaks: Int)

    /** Imports the statement into one account. Each row is stored once, keyed by its transaction number. */
    fun import(context: Context, uri: Uri, account: String, sink: TransactionSink): Result {
        PDFBoxResourceLoader.init(context)
        val text = context.contentResolver.openInputStream(uri)?.use { input ->
            PDDocument.load(input).use { doc -> PDFTextStripper().getText(doc) }
        } ?: throw IllegalArgumentException("فایل خوانده نشد")
        val cleaned = invisibleMarks.replace(normalizeDigits(text), " ")

        val anchors = mutableListOf<Triple<Int, String, String>>()
        timedRow.findAll(cleaned).forEach { m ->
            anchors += Triple(m.range.first, m.groupValues[2], m.groupValues[4])
        }
        reversedRow.findAll(cleaned).forEach { m ->
            anchors += Triple(m.range.first, m.groupValues[3], m.groupValues[1])
        }
        anchors.sortBy { it.first }

        val amounts = fourAmounts.findAll(cleaned).toList()
        if (amounts.isEmpty() || amounts.size != anchors.size) {
            AppLog.error("statement: ${amounts.size} amount rows and ${anchors.size} date rows")
            throw IllegalStateException(
                "${amounts.size} ردیف مبلغ و ${anchors.size} ردیف تاریخ خوانده شد؛ ساختار فایل فرق دارد"
            )
        }

        val rows = amounts.zip(anchors).map { (m, anchor) ->
            val day = Jalali.findIsoDay(anchor.second)
            val values = m.value.split(Regex("\\s+")).map { it.replace(",", "").toLong() }
            val options = if (day == null) emptyList() else candidateBalances(values)
            if (options.isEmpty()) AppLog.error("statement row ${anchor.third} could not be read")
            Row(anchor.third, day, options)
        }
        val breaks = resolveChain(rows)

        var added = 0
        var duplicates = 0
        var skipped = 0
        for (row in rows.asReversed()) {
            val solved = row.solved
            val millis = row.day?.let { Fmt.parseDay(it) }
            if (solved == null || millis == null) {
                skipped++
                continue
            }
            val withdraw = solved[1]
            val deposit = solved[2]
            val isExpense = withdraw != 0L
            val value = if (isExpense) withdraw else deposit
            if (value == 0L) {
                skipped++
                continue
            }
            val tx = Tx(
                id = 0,
                date = millis,
                amount = value / 10,
                type = if (isExpense) TxType.EXPENSE else TxType.INCOME,
                category = Categories.OTHER,
                description = "تراکنش ${row.txId}",
                source = SOURCE_PDF,
                balance = solved[3] / 10,
                account = account,
            )
            if (sink.insert(tx, "pdf:${row.txId}")) added++ else duplicates++
        }
        AppLog.info("statement import: $added added, $duplicates duplicates, $skipped skipped, $breaks breaks")
        return Result(added, duplicates, skipped, breaks)
    }

    /** Every (before, withdrawal, deposit, after) reading of four printed amounts that adds up. */
    private fun candidateBalances(values: List<Long>): List<LongArray> {
        val found = mutableListOf<LongArray>()
        for (p in permutations(values)) {
            if (p[0] - p[1] + p[2] == p[3] && (p[1] == 0L || p[2] == 0L)) {
                if (found.none { it.contentEquals(p) }) found += p
            }
        }
        return found
    }

    /** Picks one reading per row. Rows are newest first; the chain runs oldest to newest. */
    private fun resolveChain(rows: List<Row>): Int {
        var breaks = 0
        var expected: Long? = null
        val ordered = rows.asReversed()
        for ((index, row) in ordered.withIndex()) {
            if (row.options.isEmpty()) {
                row.solved = null
                expected = null
                continue
            }
            var chosen: LongArray? = expected?.let { e -> row.options.firstOrNull { it[0] == e } }
            if (expected != null && chosen == null) breaks++
            if (chosen == null) {
                chosen = row.options[0]
                val newer = ordered.getOrNull(index + 1)?.options
                if (row.options.size > 1 && !newer.isNullOrEmpty()) {
                    val newerBefores = newer.map { it[0] }.toSet()
                    chosen = row.options.firstOrNull { newerBefores.contains(it[3]) } ?: chosen
                }
            }
            row.solved = chosen
            expected = chosen[3]
        }
        return breaks
    }

    private fun permutations(values: List<Long>): List<LongArray> {
        val out = mutableListOf<LongArray>()
        fun build(current: List<Long>, remaining: List<Long>) {
            if (remaining.isEmpty()) {
                out += current.toLongArray()
                return
            }
            for (i in remaining.indices) {
                build(current + remaining[i], remaining.filterIndexed { j, _ -> j != i })
            }
        }
        build(emptyList(), values)
        return out
    }
}
