package com.bankledger.app

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.provider.Telephony

/** Receives incoming SMS and stores the bank ones. */
class SmsReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        AppLog.init(context)
        if (intent.action != Telephony.Sms.Intents.SMS_RECEIVED_ACTION) return
        val messages = Telephony.Sms.Intents.getMessagesFromIntent(intent) ?: return
        val db = LedgerDb.get(context)
        messages.groupBy { it.originatingAddress }.values.forEach { parts ->
            val body = parts.joinToString("") { it.messageBody.orEmpty() }
            val first = parts.first()
            try {
                SmsParser.parse(body, first.timestampMillis, db.ignoredWords(), first.originatingAddress)
                    ?.let { (tx, key) -> db.insert(tx, key) }
            } catch (e: Exception) {
                AppLog.error("sms receive failed (${e.javaClass.simpleName})")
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
        AppLog.error("inbox import failed (${e.javaClass.simpleName})")
    }
    AppLog.info("inbox import: $added rows added")
    return added
}

/** Reads SMS texts pasted in the app, separated by lines of ---. Returns how many were added. */
fun importPastedSms(db: LedgerDb, text: String, account: String?): Int {
    val ignored = db.ignoredWords()
    val now = System.currentTimeMillis()
    val added = text.split(Regex("^---$", RegexOption.MULTILINE)).count { body ->
        val (tx, key) = SmsParser.parse(body.trim(), now, ignored) ?: return@count false
        db.insert(if (account != null) tx.copy(account = account) else tx, key)
    }
    AppLog.info("pasted sms: $added rows added")
    return added
}
