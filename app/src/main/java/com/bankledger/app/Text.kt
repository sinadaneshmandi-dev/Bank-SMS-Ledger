package com.bankledger.app

/** Converts Persian and Arabic-Indic digits to ASCII digits. */
fun normalizeDigits(s: String): String = buildString(s.length) {
    for (ch in s) {
        append(
            when (ch) {
                in '\u06F0'..'\u06F9' -> '0' + (ch - '\u06F0')
                in '\u0660'..'\u0669' -> '0' + (ch - '\u0660')
                else -> ch
            }
        )
    }
}

/**
 * Makes Persian text comparable: digits become ASCII, Arabic yeh and kaf become Persian ones,
 * and the zero-width non-joiner becomes a space.
 */
fun normalizePersian(s: String): String =
    normalizeDigits(s).replace('\u064A', '\u06CC').replace('\u0643', '\u06A9').replace('\u200C', ' ')
