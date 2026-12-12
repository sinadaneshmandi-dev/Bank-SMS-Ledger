package com.bankledger.app

enum class TxType { INCOME, EXPENSE }

const val DEFAULT_ACCOUNT = "حساب اصلی"
const val SOURCE_SMS = "پیامک"
const val SOURCE_PDF = "صورت‌حساب"
const val SOURCE_MANUAL = "دستی"
const val SOURCE_EXCEL = "اکسل"

/** Amounts are stored in toman (تومان). Rial figures from the banks are divided by ten on the way in. */
data class Tx(
    val id: Long,
    val date: Long,
    val amount: Long,
    val type: TxType,
    val category: String,
    val description: String,
    val source: String,
    val balance: Long? = null,
    val account: String = DEFAULT_ACCOUNT,
    val key: String? = null,
)

/** Where imported transactions are stored. The database implements it, so importers do not depend on SQLite. */
fun interface TransactionSink {
    /** Returns true when the transaction was stored, false when it already existed or the user deleted it before. */
    fun insert(tx: Tx, key: String?): Boolean
}
