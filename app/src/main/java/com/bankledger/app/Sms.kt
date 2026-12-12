package com.bankledger.app

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.provider.Telephony
import java.security.MessageDigest
import java.util.Calendar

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
 * Turns a bank SMS into a transaction. Amounts are stored in toman; bank figures are usually in rial.
 * A message is a bank movement only when it names a known bank or shows a balance, and has a debit or credit word.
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
    private val jalaliDate = Regex("""(\d{4})/(\d{1,2})/(\d{1,2})""")
    private val jalaliMonthDays = intArrayOf(31, 31, 31, 31, 31, 31, 30, 30, 30, 30, 30, 29)
    private val gregorianMonthDays = intArrayOf(31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)

    private fun normalizeText(text: String): String =
        normalizeDigits(text).replace('\u064A', '\u06CC').replace('\u0643', '\u06A9').replace('\u200C', ' ')

    /**
     * Returns the transaction and its dedupe key, or null when the text is not a bank movement.
     * A message that contains one of the ignored words is skipped.
     */
    fun parse(body: String, timestamp: Long, ignored: List<String> = emptyList(), sender: String? = null): Pair<Tx, String>? {
        // Banks often write Arabic yeh and kaf (ي, ك), while the keywords use Persian ones (ی, ک)
        val text = normalizeText(body)
        val ignoredHit = ignored.firstOrNull { it.isNotBlank() && text.contains(normalizeText(it.trim()), ignoreCase = true) }
        if (ignoredHit != null) {
            AppLog.debug("sms skipped, ignored word '$ignoredHit': " + body.take(60))
            return null
        }
        val number = normalizeDigits(sender.orEmpty()).filter { it.isDigit() || it == '+' }
        if (personalSender.matches(number)) {
            AppLog.debug("sms skipped, sent from a personal number")
            return null
        }
        if (notTransaction.containsMatchIn(text)) {
            AppLog.debug("sms skipped, not a transaction: " + body.take(60))
            return null
        }
        val type = when {
            expenseWords.any { text.contains(it, ignoreCase = true) } -> TxType.EXPENSE
            incomeWords.any { text.contains(it, ignoreCase = true) } -> TxType.INCOME
            else -> {
                AppLog.debug("sms skipped, no debit or credit keyword: " + body.take(60))
                return null
            }
        }
        val bank = detectBank(text)
        val balance = findBalance(text)
        if (bank == null && (balance == null || !accountWord.containsMatchIn(text))) {
            AppLog.debug("sms skipped, not from a bank: " + body.take(60))
            return null
        }
        val amount = findAmount(text)
        if (amount == null || amount <= 0) {
            AppLog.debug("sms skipped, no readable amount: " + body.take(60))
            return null
        }
        val tx = Tx(
            id = 0,
            date = jalaliToMillis(text) ?: timestamp,
            amount = amount,
            type = type,
            category = Categories.guess(text, type),
            description = body.trim().take(200),
            source = SOURCE_SMS,
            balance = balance,
            account = bank ?: DEFAULT_ACCOUNT,
        )
        AppLog.debug("sms parsed: $type $amount ${tx.account} balance=${tx.balance}")
        return tx to ("sms:" + sha256(body))
    }

    /** The amount after a label such as "مبلغ" when there is one, else the first figure with a currency word. */
    private fun findAmount(text: String): Long? {
        val cleaned = text.replace(dateOrTime, " ")
        labeledAmount.find(cleaned)?.let { m -> amountToman(m)?.let { return it } }
        val figures = numberWithUnit.findAll(cleaned).toList()
        figures.firstOrNull { it.groupValues[3].isNotEmpty() }?.let { m -> amountToman(m)?.let { return it } }
        return null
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

    /** Finds the bank named in the SMS, for example "بانک شهر". Only known bank names count. */
    fun detectBank(text: String): String? =
        bankName.find(text)?.groupValues?.get(1)?.let { "بانک $it" }

    /** Reads a Jalali date such as 1405/09/19 and returns it as local midnight in milliseconds, or null. */
    fun jalaliToMillis(text: String): Long? {
        val match = jalaliDate.find(text) ?: return null
        val jy = match.groupValues[1].toInt()
        val jm = match.groupValues[2].toInt()
        val jd = match.groupValues[3].toInt()
        if (jy !in 1300..1600 || jm !in 1..12 || jd !in 1..31) return null
        val (gy, gm, gd) = jalaliToGregorian(jy, jm, jd) ?: return null
        return Calendar.getInstance().apply {
            clear()
            set(gy, gm - 1, gd)
        }.timeInMillis
    }

    /** Same arithmetic as linux/ledger.py, so both apps store the same dates. */
    private fun jalaliToGregorian(jy: Int, jm: Int, jd: Int): Triple<Int, Int, Int>? {
        val jy2 = jy - 979
        var days = 365L * jy2 + (jy2 / 33) * 8L + (jy2 % 33 + 3) / 4
        days += jalaliMonthDays.take(jm - 1).sum() + (jd - 1)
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
        val monthDays = gregorianMonthDays.copyOf()
        if (leap) monthDays[1] = 29
        for (month in monthDays.indices) {
            if (gd <= monthDays[month]) return Triple(gy.toInt(), month + 1, gd)
            gd -= monthDays[month]
        }
        return null
    }

    private fun sha256(text: String): String =
        MessageDigest.getInstance("SHA-256").digest(text.toByteArray(Charsets.UTF_8))
            .joinToString("") { "%02x".format(it) }
}

/** Receives incoming SMS and stores the bank ones. */
class SmsReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        AppLog.init(context)
        if (intent.action != Telephony.Sms.Intents.SMS_RECEIVED_ACTION) return
        val messages = Telephony.Sms.Intents.getMessagesFromIntent(intent) ?: return
        val db = LedgerDb.get(context)
        messages.groupBy { it.originatingAddress }.values.forEach { parts ->
            val body = parts.joinToString("") { it.messageBody.orEmpty() }
            try {
                SmsParser.parse(body, parts.first().timestampMillis, db.ignoredWords(), parts.first().originatingAddress)
                    ?.let { (tx, key) -> db.insert(tx, key) }
            } catch (e: Exception) {
                AppLog.error("sms receive failed", e)
            }
        }
    }
}

/** Reads the SMS inbox and stores the bank messages. Needs READ_SMS. Returns how many were added. */
fun importInbox(context: Context): Int {
    val db = LedgerDb.get(context)
    val ignored = db.ignoredWords()
    var added = 0
    try {
        context.contentResolver.query(
            Telephony.Sms.Inbox.CONTENT_URI,
            arrayOf(Telephony.Sms.BODY, Telephony.Sms.DATE, Telephony.Sms.ADDRESS),
            null, null, "date DESC"
        )?.use { c ->
            val parsed = mutableListOf<Pair<Tx, String>>()
            while (c.moveToNext()) {
                SmsParser.parse(c.getString(0).orEmpty(), c.getLong(1), ignored, c.getString(2))?.let { parsed += it }
            }
            // The inbox comes newest first; insert oldest first so ids follow the order of the messages
            for ((tx, key) in parsed.asReversed()) {
                if (db.insert(tx, key)) added++
            }
        }
    } catch (e: Exception) {
        AppLog.error("inbox import failed", e)
    }
    AppLog.info("inbox import: $added rows added")
    return added
}
