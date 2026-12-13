package com.bankledger.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class SmsParserTest {
    private val transaction = "بانک ملت\nبرداشت\nمبلغ: ۳۲۰٬۰۰۰ ریال\nمانده: ۹۸۰٬۰۰۰ ریال"

    @Test
    fun authenticationMessagesNeverBecomeTransactions() {
        val labels = listOf(
            "رمزپویا: ۱۲۳۴۵۶", "رمز‌دوم‌پویا: ۱۲۳۴۵۶", "رمزِ یک‌بار مصرف: ۱۲۳۴۵۶",
            "رمز خريد اينترنتي: ۱۲۳۴۵۶", "کد تأیید: ۱۲۳۴۵۶", "کد امنيتی: ۱۲۳۴۵۶",
            "کد صحه‌گذاری: ۱۲۳۴۵۶", "کد احراز هویت: ۱۲۳۴۵۶", "رمز: ۱۲۳۴۵۶",
            "رمز:\n۱۲۳۴۵۶", "رمز ۱۲۳۴۵۶", "OTP: 123456", "O.T.P.: 123456", "One-time password: 123456",
            "Verification code: 123456", "3-D Secure code: 123456",
        )
        for (label in labels) {
            val message = "$transaction\n$label"
            assertNull(label, SmsParser.parse(message, 0L, sender = "100001"))
            assertNull(label, SmsParser.parse(message, 0L))
        }
    }

    @Test
    fun transactionMessagesStillImport() {
        val debit = checkNotNull(SmsParser.parse("$transaction\nکد پیگیری: ۱۲۳۴۵۶", 0L, sender = "100001")).first
        assertEquals(TxType.EXPENSE, debit.type)
        assertEquals(32_000L, debit.amount)
        assertEquals(98_000L, debit.balance!!)

        val deposit = "بانک ملی\nواریز\nمبلغ: ۲۲۰٬۰۰۰ تومان\nشماره مرجع: ۱۲۳۴۵۶"
        val credit = checkNotNull(SmsParser.parse(deposit, 0L)).first
        assertEquals(TxType.INCOME, credit.type)
        assertEquals(220_000L, credit.amount)
    }
}
