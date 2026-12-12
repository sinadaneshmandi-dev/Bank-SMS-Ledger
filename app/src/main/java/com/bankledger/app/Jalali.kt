package com.bankledger.app

import java.util.Calendar
import java.util.Locale

/**
 * Jalali (Persian) calendar arithmetic. It follows the same rules as the Linux version,
 * so both apps store the same dates.
 */
object Jalali {
    private val monthDaysJalali = intArrayOf(31, 31, 31, 31, 31, 31, 30, 30, 30, 30, 30, 29)
    private val monthDaysGregorian = intArrayOf(31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
    private val dateInText = Regex("""(\d{4})/(\d{1,2})/(\d{1,2})""")

    /** The first Jalali date in the text, such as 1405/09/19, as local midnight in milliseconds, or null. */
    fun findMillis(text: String): Long? = gregorianOf(text)?.let { (y, m, d) ->
        Calendar.getInstance().apply {
            clear()
            set(y, m - 1, d)
        }.timeInMillis
    }

    /** The first Jalali date in the text as YYYY-MM-DD, or null. */
    fun findIsoDay(text: String): String? = gregorianOf(text)?.let { (y, m, d) ->
        String.format(Locale.US, "%04d-%02d-%02d", y, m, d)
    }

    private fun gregorianOf(text: String): Triple<Int, Int, Int>? {
        val match = dateInText.find(text) ?: return null
        val jy = match.groupValues[1].toInt()
        val jm = match.groupValues[2].toInt()
        val jd = match.groupValues[3].toInt()
        if (jy !in 1300..1600 || jm !in 1..12 || jd !in 1..31) return null
        return toGregorian(jy, jm, jd)
    }

    private fun toGregorian(jy: Int, jm: Int, jd: Int): Triple<Int, Int, Int>? {
        val jy2 = jy - 979
        var days = 365L * jy2 + (jy2 / 33) * 8L + (jy2 % 33 + 3) / 4
        days += monthDaysJalali.take(jm - 1).sum() + (jd - 1)
        var g = days + 79
        var gy = 1600L + 400 * (g / 146097)
        g %= 146097
        var leap = true
        if (g >= 36525) {
            g -= 1
            gy += 100 * (g / 36524)
            g %= 36524
            if (g >= 365) g += 1 else leap = false
        }
        gy += 4 * (g / 1461)
        g %= 1461
        if (g >= 366) {
            leap = false
            g -= 1
            gy += g / 365
            g %= 365
        }
        var gd = (g + 1).toInt()
        val monthDays = monthDaysGregorian.copyOf()
        if (leap) monthDays[1] = 29
        for (month in monthDays.indices) {
            if (gd <= monthDays[month]) return Triple(gy.toInt(), month + 1, gd)
            gd -= monthDays[month]
        }
        return null
    }
}
