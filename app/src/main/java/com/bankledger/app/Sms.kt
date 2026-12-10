package com.bankledger.app

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.provider.Telephony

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
 * Turns a bank SMS into a transaction. Keyword based, so it needs tuning for each bank's wording.
 * The account is the bank named in the message ("بانک شهر"), else the default account.
 */
object SmsParser {
    private val expenseWords = listOf("برداشت", "خرید", "پرداخت", "withdraw", "debit", "purchase")
    private val incomeWords = listOf("واریز", "دریافت", "deposit", "credit", "received")
    private val labeledAmount = Regex("""(?:مبلغ|amount)\D{0,20}?(\d[\d,٬.]*)""", RegexOption.IGNORE_CASE)
    private val anyAmount = Regex("""\d[\d,٬]*\d""")
    private val balancePattern = Regex("""(?:موجودی|مانده)\D{0,20}?(\d[\d,٬]*)""")
    private val bankPattern = Regex("""بانک\s+([آ-یA-Za-z]{2,20})""")

    /** Returns the transaction and its dedupe key, or null when the text is not a bank movement. */
    fun parse(body: String, timestamp: Long): Pair<Tx, String>? {
        // Banks often write Arabic yeh and kaf (ي, ك), while the keywords use Persian ones (ی, ک)
        val text = normalizeDigits(body).replace('\u064A', '\u06CC').replace('\u0643', '\u06A9')
        val type = when {
            expenseWords.any { text.contains(it, ignoreCase = true) } -> TxType.EXPENSE
            incomeWords.any { text.contains(it, ignoreCase = true) } -> TxType.INCOME
            else -> {
                AppLog.debug("sms skipped, no debit or credit keyword: " + body.take(60))
                return null
            }
        }
        val amount = findAmount(text)
        if (amount == null) {
            AppLog.debug("sms skipped, no readable amount: " + body.take(60))
            return null
        }
        val tx = Tx(
            id = 0,
            date = timestamp,
            amount = amount,
            type = type,
            category = "سایر",
            description = body.trim().take(200),
            source = "پیامک",
            balance = findBalance(text),
            account = detectBank(text) ?: DEFAULT_ACCOUNT,
        )
        AppLog.debug("sms parsed: $type $amount ${tx.account} balance=${tx.balance}")
        return tx to "sms:$timestamp:${body.hashCode()}"
    }

    private fun findAmount(text: String): Long? {
        val raw = labeledAmount.find(text)?.groupValues?.get(1)
            ?: anyAmount.find(text)?.value
            ?: return null
        return toNumber(raw)
    }

    private fun findBalance(text: String): Long? =
        balancePattern.find(text)?.groupValues?.get(1)?.let { toNumber(it) }

    private fun toNumber(raw: String): Long? =
        raw.substringBefore('.').filter { it.isDigit() }.toLongOrNull()

    /** Finds the bank named in the SMS, for example "بانک شهر". */
    fun detectBank(text: String): String? =
        bankPattern.find(text)?.groupValues?.get(1)?.let { "بانک $it" }
}

/** Receives incoming SMS and stores the bank ones. */
class SmsReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != Telephony.Sms.Intents.SMS_RECEIVED_ACTION) return
        val messages = Telephony.Sms.Intents.getMessagesFromIntent(intent) ?: return
        val db = LedgerDb.get(context)
        messages.groupBy { it.originatingAddress }.values.forEach { parts ->
            val body = parts.joinToString("") { it.messageBody.orEmpty() }
            try {
                SmsParser.parse(body, parts.first().timestampMillis)?.let { (tx, key) -> db.insert(tx, key) }
            } catch (e: Exception) {
                AppLog.error("sms receive failed", e)
            }
        }
    }
}

/** Reads the SMS inbox and stores the bank messages. Needs READ_SMS. Returns how many were added. */
fun importInbox(context: Context): Int {
    val db = LedgerDb.get(context)
    var added = 0
    try {
        context.contentResolver.query(
            Telephony.Sms.Inbox.CONTENT_URI,
            arrayOf(Telephony.Sms.BODY, Telephony.Sms.DATE),
            null, null, "date DESC"
        )?.use { c ->
            while (c.moveToNext()) {
                val (tx, key) = SmsParser.parse(c.getString(0).orEmpty(), c.getLong(1)) ?: continue
                if (db.insert(tx, key)) added++
            }
        }
    } catch (e: Exception) {
        AppLog.error("inbox import failed", e)
    }
    AppLog.info("inbox import: $added rows added")
    return added
}
