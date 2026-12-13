package com.bankledger.app

import java.text.Normalizer

/** Detects authentication texts before looking for transaction keywords or amounts. */
internal object SmsAuthentication {
    private val separators = Regex("[\\p{M}\\p{Cf}\\p{Z}\\s\\p{P}\\p{S}]+")
    private val persianLabel = Regex(
        "(?:رمز|کد)(?:پویا|یکبار|تکبار|یکمرتبه|موقت|مصرفیکبار|امنیتی|تایید|تصدیق|صحهگذاری|" +
            "اعتبارسنجی|احرازهویت|ورود|فعالسازی)|رمز(?:دوم|خریداینترنتی|پرداختاینترنتی|اینترنتی|تراکنش)",
    )
    private val inlinePassword = Regex("رمز[\\s\\p{Z}\\p{Cf}\\p{M}]*[:：=\\-–—]?\\s*\\d{4,10}(?!\\d)")
    private val englishLabel = Regex(
        """(?<![a-z])(?:o[.\s]*t[.\s]*p|one[\s-]*time[\s-]*(?:pass\s*(?:word|code)|pin|code)|(?:verification|authentication|security|login|activation|confirmation)\s+(?:code|pin)|3[\s-]*d[\s-]*secure)(?![a-z])""",
        RegexOption.IGNORE_CASE,
    )

    fun matches(body: String): Boolean {
        val folded = normalizePersian(Normalizer.normalize(body, Normalizer.Form.NFKD))
        return persianLabel.containsMatchIn(separators.replace(folded, "")) ||
            inlinePassword.containsMatchIn(folded) || englishLabel.containsMatchIn(folded)
    }
}
