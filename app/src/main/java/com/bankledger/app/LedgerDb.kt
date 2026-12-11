package com.bankledger.app

import android.content.ContentValues
import android.content.Context
import android.database.Cursor
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper

enum class TxType { INCOME, EXPENSE }

const val DEFAULT_ACCOUNT = "حساب اصلی"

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
)

class LedgerDb private constructor(context: Context) :
    SQLiteOpenHelper(context, "ledger.db", null, 2) {

    companion object {
        @Volatile
        private var instance: LedgerDb? = null

        fun get(context: Context): LedgerDb =
            instance ?: synchronized(this) {
                instance ?: LedgerDb(context.applicationContext).also { instance = it }
            }
    }

    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL(
            "CREATE TABLE tx (" +
                "id INTEGER PRIMARY KEY AUTOINCREMENT, " +
                "date INTEGER NOT NULL, " +
                "amount INTEGER NOT NULL, " +
                "type TEXT NOT NULL, " +
                "category TEXT NOT NULL, " +
                "description TEXT NOT NULL, " +
                "source TEXT NOT NULL, " +
                "dedupe_key TEXT UNIQUE, " +
                "balance INTEGER, " +
                "account TEXT NOT NULL DEFAULT '$DEFAULT_ACCOUNT')"
        )
        db.execSQL("CREATE TABLE account (name TEXT PRIMARY KEY, bank TEXT)")
        db.execSQL("INSERT OR IGNORE INTO account (name) VALUES ('$DEFAULT_ACCOUNT')")
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) {
        val existing = mutableListOf<String>()
        db.rawQuery("PRAGMA table_info(tx)", null).use { c ->
            while (c.moveToNext()) existing += c.getString(1)
        }
        if ("balance" !in existing) db.execSQL("ALTER TABLE tx ADD COLUMN balance INTEGER")
        if ("account" !in existing) {
            db.execSQL("ALTER TABLE tx ADD COLUMN account TEXT NOT NULL DEFAULT '$DEFAULT_ACCOUNT'")
        }
        db.execSQL("CREATE TABLE IF NOT EXISTS account (name TEXT PRIMARY KEY, bank TEXT)")
        db.execSQL("INSERT OR IGNORE INTO account (name) VALUES ('$DEFAULT_ACCOUNT')")
    }

    /** Stores the transaction. Returns false when a transaction with the same key already exists. */
    fun insert(tx: Tx, key: String?): Boolean {
        ensureAccount(tx.account)
        val values = ContentValues().apply {
            put("date", tx.date)
            put("amount", tx.amount)
            put("type", tx.type.name)
            put("category", tx.category)
            put("description", tx.description)
            put("source", tx.source)
            put("dedupe_key", key)
            put("balance", tx.balance)
            put("account", tx.account)
        }
        val id = writableDatabase.insertWithOnConflict("tx", null, values, SQLiteDatabase.CONFLICT_IGNORE)
        return id != -1L
    }

    /** All transactions, newest first, or one account's when account is not null. */
    fun all(account: String? = null): List<Tx> {
        val selection = if (account != null) "account = ?" else null
        val args = if (account != null) arrayOf(account) else null
        return readableDatabase.query(
            "tx", null, selection, args, null, null, "date DESC, id DESC"
        ).use { readAll(it) }
    }

    fun accountNames(): List<String> =
        readableDatabase.rawQuery("SELECT name FROM account WHERE name != ? ORDER BY name", arrayOf(DEFAULT_ACCOUNT)).use { c ->
            buildList { while (c.moveToNext()) add(c.getString(0)) }
        }

    /** Adds the account when it is not known yet, and returns its name. */
    fun ensureAccount(name: String, bank: String? = null): String {
        val clean = name.trim().ifBlank { DEFAULT_ACCOUNT }
        val values = ContentValues().apply {
            put("name", clean)
            put("bank", bank)
        }
        writableDatabase.insertWithOnConflict("account", null, values, SQLiteDatabase.CONFLICT_IGNORE)
        return clean
    }

    fun delete(id: Long) {
        writableDatabase.delete("tx", "id = ?", arrayOf(id.toString()))
    }

    private fun readAll(c: Cursor): List<Tx> {
        val out = mutableListOf<Tx>()
        while (c.moveToNext()) {
            out += Tx(
                id = c.getLong(c.getColumnIndexOrThrow("id")),
                date = c.getLong(c.getColumnIndexOrThrow("date")),
                amount = c.getLong(c.getColumnIndexOrThrow("amount")),
                type = TxType.valueOf(c.getString(c.getColumnIndexOrThrow("type"))),
                category = c.getString(c.getColumnIndexOrThrow("category")),
                description = c.getString(c.getColumnIndexOrThrow("description")),
                source = c.getString(c.getColumnIndexOrThrow("source")),
                balance = c.getColumnIndexOrThrow("balance").let { if (c.isNull(it)) null else c.getLong(it) },
                account = c.getString(c.getColumnIndexOrThrow("account")),
            )
        }
        return out
    }
}


/**
 * Balance of one account: its newest printed balance plus every movement after it.
 * An account with no printed balance starts from zero, so its balance is the sum of its movements.
 */
fun accountBalance(txs: List<Tx>): Long {
    val ordered = txs.sortedWith(compareBy<Tx>({ it.date }, { it.id }))
    val anchor = ordered.indexOfLast { it.balance != null }
    var balance = if (anchor >= 0) ordered[anchor].balance ?: 0L else 0L
    for (tx in ordered.drop(anchor + 1)) {
        balance += if (tx.type == TxType.INCOME) tx.amount else -tx.amount
    }
    return balance
}

/** Sum of every account's balance, each worked out on its own. */
fun totalBalance(txs: List<Tx>): Long = txs.groupBy { it.account }.values.sumOf { accountBalance(it) }
