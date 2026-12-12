package com.bankledger.app

import java.text.ParseException
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** Number and date formatting, shared by the screen, the reports and the exports. */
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

    /** Reads an amount typed by the user in toman: only its digits count, so "1,250,000" is 1250000. */
    fun parseAmount(text: String): Long? = normalizeDigits(text).filter { it.isDigit() }.toLongOrNull()
}
