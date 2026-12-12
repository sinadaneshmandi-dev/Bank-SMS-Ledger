package com.bankledger.app

import java.security.MessageDigest

/**
 * Reads a bank SMS into a transaction. Amounts are stored in toman; bank figures are usually in rial.
 * A message counts only when it has a debit or credit word, names a known bank or shows a balance next to an
 * account word, and has a readable amount.
 */
object SmsParser {
    private val expenseWords = listOf("برداشت", "خرید", "پرداخت", "کاهش اعتبار", "withdraw", "debit", "purchase")
    private val incomeWords = listOf("واریز", "دریافت", "افزایش اعتبار", "deposit", "credit", "received")
    private val knownBanks = listOf(
        "شهر", "ملت", "پاسارگاد", "سامان", "ملی", "تجارت", "صادرات", "پارسیان", "کشاورزی", "مسکن", "رفاه",
        "سپه", "مهر", "ایران زمین", "اقتصاد نوین", "پست بانک", "آینده", "سرمایه", "گردشگری", "انصار",
        "کارآفرین", "خاورمیانه", "توسعه تعاون",
    ).sortedByDescending { it.length }
    private val bankName = Regex("""بانک\s+(?:قرض\s*الحسنه\s+)?(${knownBanks.joinToString("|")})(?![\u0600-\u06FF])""")

    /** A mobile number used as a sender, such as 09121234567 or +98912...; banks send from short codes. */
    private val personalSender = Regex("""^(\+98|0098|0)9\d{9}$""")
    /** One-time codes, prizes and ads are not movements, even when they name a bank. */
    private val notTransaction = Regex("رمز یکبار|رمز پویا|کد تایید|کد یکبار|قرعه|جایزه|تبلیغ")
    /** Account or card wording, which a balance line needs when no known bank is named. */
    private val accountWord = Regex("حساب|کارت|سپرده|شبا")

    /** A number, an optional "هزار", and an optional currency word. Group 1 is the number, 2 "هزار", 3 the currency. */
    private val numberWithUnit = Regex(
        """(?<![\d/.])(\d{1,3}(?:[,٬]\d{3})+|\d+)(?![\d/:])\s*(هزار\s*)?(ریال|تومان|تومن)?"""
    )
    private val labeledAmount = Regex("""(?:مبلغ|amount)(?:\s+تراکنش)?\s*[:：]?\s*""" + numberWithUnit.pattern, RegexOption.IGNORE_CASE)
    private val balanceLabel = Regex("""(?:موجودی|مانده)(?:\s+حساب)?\s*[:：]?\s*""" + numberWithUnit.pattern)
    private val dateOrTime = Regex("""\d{4}/\d{1,2}/\d{1,2}|\d{1,2}:\d{2}(?::\d{2})?""")

    /** Returns the transaction and its dedupe key, or null when the text is not a bank movement. */
    fun parse(body: String, timestamp: Long, ignored: List<String> = emptyList(), sender: String? = null): Pair<Tx, String>? {
        val text = normalizePersian(body)
        rejection(text, ignored, sender)?.let { return skipped(body, it) }
        val kind = movementType(text) ?: return skipped(body, "no debit or credit keyword")
        val bank = detectBank(text)
        val balance = findBalance(text)
        if (bank == null && (balance == null || !accountWord.containsMatchIn(text))) {
            return skipped(body, "not from a bank")
        }
        val amount = findAmount(text)?.takeIf { it > 0 } ?: return skipped(body, "no readable amount")
        val tx = Tx(
            id = 0,
            date = Jalali.findMillis(text) ?: timestamp,
            amount = amount,
            type = kind,
            category = Categories.guess(text, kind),
            description = body.trim().take(200),
            source = SOURCE_SMS,
            balance = balance,
            account = bank ?: DEFAULT_ACCOUNT,
        )
        AppLog.debug("sms parsed: $kind $amount ${tx.account} balance=${tx.balance}")
        return tx to ("sms:" + sha256(body))
    }

    private fun skipped(body: String, reason: String): Pair<Tx, String>? {
        AppLog.debug("sms skipped, $reason: ${body.take(60)}")
        return null
    }

    /** Why the message must not be read at all, or null when it may be read. */
    private fun rejection(text: String, ignored: List<String>, sender: String?): String? {
        val hit = ignored.firstOrNull { it.isNotBlank() && text.contains(normalizePersian(it.trim()), ignoreCase = true) }
        return when {
            hit != null -> "ignored word '$hit'"
            isPersonalSender(sender) -> "sent from a personal number"
            notTransaction.containsMatchIn(text) -> "not a transaction"
            else -> null
        }
    }

    private fun isPersonalSender(sender: String?): Boolean {
        val number = normalizeDigits(sender.orEmpty()).filter { it.isDigit() || it == '+' }
        return personalSender.matches(number)
    }

    private fun movementType(text: String): TxType? = when {
        expenseWords.any { text.contains(it, ignoreCase = true) } -> TxType.EXPENSE
        incomeWords.any { text.contains(it, ignoreCase = true) } -> TxType.INCOME
        else -> null
    }

    /** The amount after a label such as "مبلغ" when there is one, else the first figure with a currency word. */
    private fun findAmount(text: String): Long? {
        val cleaned = text.replace(dateOrTime, " ")
        val labeled = labeledAmount.find(cleaned)?.let { amountToman(it) }
        if (labeled != null) return labeled
        return numberWithUnit.findAll(cleaned).firstOrNull { it.groupValues[3].isNotEmpty() }?.let { amountToman(it) }
    }

    private fun findBalance(text: String): Long? =
        balanceLabel.find(text.replace(dateOrTime, " "))?.let { amountToman(it) }

    /** Turns one figure into toman. Rial is the banks' usual unit and the default, so it is divided by ten. */
    private fun amountToman(match: MatchResult): Long? {
        val printed = match.groupValues[1]
        val digits = printed.filter { it.isDigit() }
        // Card, account and reference numbers are long and have no separators, so they are not amounts
        if (digits.isEmpty() || (digits.length >= 9 && !printed.contains(',') && !printed.contains('٬'))) return null
        var value = digits.toLongOrNull() ?: return null
        if (match.groupValues[2].isNotEmpty()) {
            value = try { Math.multiplyExact(value, 1000L) } catch (_: ArithmeticException) { return null }
        }
        return when (match.groupValues[3]) {
            "تومان", "تومن" -> value
            else -> value / 10
        }
    }

    /** The bank named in the SMS, for example "بانک شهر". Only known bank names count. */
    private fun detectBank(text: String): String? =
        bankName.find(text)?.groupValues?.get(1)?.let { "بانک $it" }

    private fun sha256(text: String): String =
        MessageDigest.getInstance("SHA-256").digest(text.toByteArray(Charsets.UTF_8))
            .joinToString("") { "%02x".format(it) }
}
