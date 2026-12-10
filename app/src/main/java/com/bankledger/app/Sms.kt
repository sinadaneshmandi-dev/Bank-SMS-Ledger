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

/** Turns a bank SMS into a transaction. Keyword based, so it needs tuning for each bank's wording. */
object SmsParser {
    private val expenseWords = listOf("برداشت", "خرید", "پرداخت", "withdraw", "debit", "purchase")
    private val incomeWords = listOf("واریز", "دریافت", "deposit", "credit", "received")
    private val labeledAmount = Regex("""(?:مبلغ|amount)\D{0,20}?(\d[\d,٬.]*)""", RegexOption.IGNORE_CASE)
    private val anyAmount = Regex("""\d[\d,٬]*\d""")

    /** Returns the transaction and its dedupe key, or null when the text is not a bank movement. */
    fun parse(body: String, timestamp: Long): Pair<Tx, String>? {
        // Banks often write Arabic yeh and kaf (ي, ك), while the keywords use Persian ones (ی, ک)
        val text = normalizeDigits(body).replace('\u064A', '\u06CC').replace('\u0643', '\u06A9')
        val type = when {
            expenseWords.any { text.contains(it, ignoreCase = true) } -> TxType.EXPENSE
            incomeWords.any { text.contains(it, ignoreCase = true) } -> TxType.INCOME
            else -> return null
        }
        val amount = findAmount(text) ?: return null
        val tx = Tx(0, timestamp, amount, type, "سایر", body.trim().take(200), "پیامک")
        return tx to "sms:$timestamp:${body.hashCode()}"
    }

    private fun findAmount(text: String): Long? {
        val raw = labeledAmount.find(text)?.groupValues?.get(1)
            ?: anyAmount.find(text)?.value
            ?: return null
        return raw.substringBefore('.').filter { it.isDigit() }.toLongOrNull()
    }
}

/** Receives incoming SMS and stores the bank ones. */
class SmsReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != Telephony.Sms.Intents.SMS_RECEIVED_ACTION) return
        val messages = Telephony.Sms.Intents.getMessagesFromIntent(intent) ?: return
        val db = LedgerDb.get(context)
        messages.groupBy { it.originatingAddress }.values.forEach { parts ->
            val body = parts.joinToString("") { it.messageBody.orEmpty() }
            SmsParser.parse(body, parts.first().timestampMillis)?.let { (tx, key) -> db.insert(tx, key) }
        }
    }
}

/** Reads the SMS inbox and stores the bank messages. Needs READ_SMS. Returns how many were added. */
fun importInbox(context: Context): Int {
    val db = LedgerDb.get(context)
    var added = 0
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
    return added
}
