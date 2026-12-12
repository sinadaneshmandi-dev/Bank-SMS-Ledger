package com.bankledger.app

import android.content.ContentValues
import android.content.Context
import android.database.Cursor
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper

/** Schema version 4 converts the stored amounts from rial to toman. */
private const val DB_VERSION = 4

/** The SQLite store: transactions, accounts, keys of deleted messages and ignored words. */
class LedgerDb private constructor(context: Context) :
    SQLiteOpenHelper(context, "ledger.db", null, DB_VERSION), TransactionSink {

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
        createTables(db)
    }

    private fun createTables(db: SQLiteDatabase) {
        db.execSQL("CREATE TABLE IF NOT EXISTS account (name TEXT PRIMARY KEY, bank TEXT)")
        // Keys of messages the user deleted, so they are not read again
        db.execSQL("CREATE TABLE IF NOT EXISTS skip (dedupe_key TEXT PRIMARY KEY)")
        // Words that make a message be skipped
        db.execSQL("CREATE TABLE IF NOT EXISTS ignore_word (word TEXT PRIMARY KEY)")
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
        createTables(db)
        if (oldVersion < 4) convertRialToToman(db)
    }

    /**
     * Earlier versions stored rial, and their SMS imports were too permissive,
     * so the SMS rows are marked for review until a strict inbox read can repair them.
     */
    private fun convertRialToToman(db: SQLiteDatabase) {
        db.execSQL("UPDATE tx SET amount = amount / 10, balance = CASE WHEN balance IS NULL THEN NULL ELSE balance / 10 END")
        db.execSQL("UPDATE tx SET category = '${Categories.REVIEW}' WHERE source = '$SOURCE_SMS'")
    }

    /** Stores the transaction. Returns false when it already exists, or the user deleted it before. */
    override fun insert(tx: Tx, key: String?): Boolean {
        if (key != null && isSkipped(key)) return false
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
        val inserted = writableDatabase.insertWithOnConflict("tx", null, values, SQLiteDatabase.CONFLICT_IGNORE) != -1L
        if (inserted) return true
        return key != null && tx.source == SOURCE_SMS && repairLegacyRow(key, values)
    }

    /** A strict parse can repair a legacy row marked for review, without overwriting user edits. */
    private fun repairLegacyRow(key: String, values: ContentValues): Boolean {
        val updated = writableDatabase.update(
            "tx", values,
            "dedupe_key = ? AND category = ? AND source = ?",
            arrayOf(key, Categories.REVIEW, SOURCE_SMS),
        )
        if (updated > 0) AppLog.info("legacy SMS corrected from inbox: $key")
        return updated > 0
    }

    /** Saves the changes to a transaction, found by its id. */
    fun update(tx: Tx) {
        ensureAccount(tx.account)
        val values = ContentValues().apply {
            put("date", tx.date)
            put("amount", tx.amount)
            put("type", tx.type.name)
            put("category", tx.category)
            put("description", tx.description)
            put("account", tx.account)
        }
        writableDatabase.update("tx", values, "id = ?", arrayOf(tx.id.toString()))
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

    /** Deletes the transaction. A message it came from is remembered, so it is not read again. */
    fun delete(id: Long) {
        val key = readableDatabase.query("tx", arrayOf("dedupe_key"), "id = ?", arrayOf(id.toString()), null, null, null)
            .use { c -> if (c.moveToFirst() && !c.isNull(0)) c.getString(0) else null }
        if (key != null) {
            writableDatabase.execSQL("INSERT OR IGNORE INTO skip (dedupe_key) VALUES (?)", arrayOf<Any>(key))
        }
        writableDatabase.delete("tx", "id = ?", arrayOf(id.toString()))
    }

    fun ignoredWords(): List<String> =
        readableDatabase.rawQuery("SELECT word FROM ignore_word ORDER BY word", null).use { c ->
            buildList { while (c.moveToNext()) add(c.getString(0)) }
        }

    fun addIgnoredWord(word: String) {
        val clean = word.trim()
        if (clean.isEmpty()) return
        val values = ContentValues().apply { put("word", clean) }
        writableDatabase.insertWithOnConflict("ignore_word", null, values, SQLiteDatabase.CONFLICT_IGNORE)
    }

    fun removeIgnoredWord(word: String) {
        writableDatabase.delete("ignore_word", "word = ?", arrayOf(word))
    }

    private fun isSkipped(key: String): Boolean =
        readableDatabase.rawQuery("SELECT 1 FROM skip WHERE dedupe_key = ?", arrayOf(key)).use { it.moveToFirst() }

    private fun readAll(c: Cursor): List<Tx> {
        val out = mutableListOf<Tx>()
        while (c.moveToNext()) out += c.toTx()
        return out
    }

    private fun Cursor.toTx(): Tx {
        fun column(name: String) = getColumnIndexOrThrow(name)
        return Tx(
            id = getLong(column("id")),
            date = getLong(column("date")),
            amount = getLong(column("amount")),
            type = TxType.valueOf(getString(column("type"))),
            category = getString(column("category")),
            description = getString(column("description")),
            source = getString(column("source")),
            balance = if (isNull(column("balance"))) null else getLong(column("balance")),
            account = getString(column("account")),
            key = if (isNull(column("dedupe_key"))) null else getString(column("dedupe_key")),
        )
    }
}
