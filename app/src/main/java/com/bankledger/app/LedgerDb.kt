package com.bankledger.app

import android.content.ContentValues
import android.content.Context
import android.database.Cursor
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper

enum class TxType { INCOME, EXPENSE }

data class Tx(
    val id: Long,
    val date: Long,
    val amount: Long,
    val type: TxType,
    val category: String,
    val description: String,
    val source: String,
)

class LedgerDb private constructor(context: Context) :
    SQLiteOpenHelper(context, "ledger.db", null, 1) {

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
                "dedupe_key TEXT UNIQUE)"
        )
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) = Unit

    /** Stores the transaction. Returns false when a transaction with the same key already exists. */
    fun insert(tx: Tx, key: String?): Boolean {
        val values = ContentValues().apply {
            put("date", tx.date)
            put("amount", tx.amount)
            put("type", tx.type.name)
            put("category", tx.category)
            put("description", tx.description)
            put("source", tx.source)
            put("dedupe_key", key)
        }
        return writableDatabase.insertWithOnConflict(
            "tx", null, values, SQLiteDatabase.CONFLICT_IGNORE
        ) != -1L
    }

    fun all(): List<Tx> =
        readableDatabase.rawQuery(
            "SELECT id, date, amount, type, category, description, source FROM tx ORDER BY date DESC, id DESC",
            null
        ).use { readAll(it) }

    fun delete(id: Long) {
        writableDatabase.delete("tx", "id = ?", arrayOf(id.toString()))
    }

    private fun readAll(c: Cursor): List<Tx> {
        val out = mutableListOf<Tx>()
        while (c.moveToNext()) {
            out += Tx(
                id = c.getLong(0),
                date = c.getLong(1),
                amount = c.getLong(2),
                type = TxType.valueOf(c.getString(3)),
                category = c.getString(4),
                description = c.getString(5),
                source = c.getString(6),
            )
        }
        return out
    }
}
