"""SQLite storage: transactions, accounts, keys of deleted messages and ignored words."""

import sqlite3

from .constants import DB_PATH, DEFAULT_ACCOUNT, REVIEW, SOURCE_SMS
from .models import Tx

TX_COLUMNS = "id, day, amount, type, category, description, source, balance, account, dedupe_key"


class Ledger:
    """One SQLite file. A deleted message's key is remembered, so the message is not imported again."""

    DB_VERSION = 2

    def __init__(self, path=DB_PATH):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path)
        self._create_tables()
        self._migrate()
        self.conn.execute("INSERT OR IGNORE INTO account (name) VALUES (?)", (DEFAULT_ACCOUNT,))
        self.conn.commit()

    def _create_tables(self):
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS tx ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "day TEXT NOT NULL, "
            "amount INTEGER NOT NULL, "
            "type TEXT NOT NULL, "
            "category TEXT NOT NULL, "
            "description TEXT NOT NULL, "
            "source TEXT NOT NULL, "
            "dedupe_key TEXT UNIQUE, "
            "balance INTEGER, "
            f"account TEXT NOT NULL DEFAULT '{DEFAULT_ACCOUNT}')"
        )
        self.conn.execute("CREATE TABLE IF NOT EXISTS account (name TEXT PRIMARY KEY, bank TEXT)")
        self.conn.execute("CREATE TABLE IF NOT EXISTS skip (dedupe_key TEXT PRIMARY KEY)")
        self.conn.execute("CREATE TABLE IF NOT EXISTS ignore_word (word TEXT PRIMARY KEY)")

    def _migrate(self):
        """Adds the columns older databases lack, and converts stored rial to toman once."""
        columns = [row[1] for row in self.conn.execute("PRAGMA table_info(tx)")]
        if "balance" not in columns:
            self.conn.execute("ALTER TABLE tx ADD COLUMN balance INTEGER")
        if "account" not in columns:
            self.conn.execute(f"ALTER TABLE tx ADD COLUMN account TEXT NOT NULL DEFAULT '{DEFAULT_ACCOUNT}'")
        version = self.conn.execute("PRAGMA user_version").fetchone()[0]
        if version < self.DB_VERSION:
            # Earlier releases stored rial. Old SMS imports are held for review until strict parsing can repair them.
            self.conn.execute(
                "UPDATE tx SET amount = amount / 10, balance = CASE WHEN balance IS NULL THEN NULL ELSE balance / 10 END"
            )
            self.conn.execute("UPDATE tx SET category = ? WHERE source = ?", (REVIEW, SOURCE_SMS))
            self.conn.execute(f"PRAGMA user_version = {self.DB_VERSION}")

    def insert(self, tx, key=None):
        """Stores a transaction. Returns False for a deleted message, or one already stored."""
        self.ensure_account(tx.account)
        if key and self.is_skipped(key):
            return False
        cursor = self.conn.execute(
            "INSERT OR IGNORE INTO tx "
            "(day, amount, type, category, description, source, dedupe_key, balance, account) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (tx.day, tx.amount, tx.type, tx.category, tx.description, tx.source, key, tx.balance, tx.account),
        )
        stored = cursor.rowcount == 1 or (bool(key) and tx.source == SOURCE_SMS and self._repair_review_row(tx, key))
        self.conn.commit()
        return stored

    def _repair_review_row(self, tx, key):
        """A strict SMS parse repairs a legacy row marked for review, without touching rows the user has edited."""
        repaired = self.conn.execute(
            "UPDATE tx SET day = ?, amount = ?, type = ?, category = ?, description = ?, balance = ?, account = ? "
            "WHERE dedupe_key = ? AND category = ? AND source = ?",
            (tx.day, tx.amount, tx.type, tx.category, tx.description, tx.balance, tx.account, key, REVIEW, SOURCE_SMS),
        )
        return repaired.rowcount > 0

    def update(self, tx):
        self.ensure_account(tx.account)
        self.conn.execute(
            "UPDATE tx SET day = ?, amount = ?, type = ?, category = ?, description = ?, account = ? WHERE id = ?",
            (tx.day, tx.amount, tx.type, tx.category, tx.description, tx.account, tx.id),
        )
        self.conn.commit()

    def all(self, account=None):
        """All transactions, newest first, or only one account's when account is given."""
        query = f"SELECT {TX_COLUMNS} FROM tx"
        params = ()
        if account:
            query += " WHERE account = ?"
            params = (account,)
        rows = self.conn.execute(query + " ORDER BY day DESC, id DESC", params).fetchall()
        return [Tx(*row) for row in rows]

    def account_names(self):
        """Named accounts only, so the default account does not appear in the account list."""
        rows = self.conn.execute("SELECT name FROM account WHERE name != ? ORDER BY name", (DEFAULT_ACCOUNT,))
        return [row[0] for row in rows]

    def ensure_account(self, name, bank=None):
        """Adds the account when it is not known yet, and returns its name."""
        name = (name or DEFAULT_ACCOUNT).strip() or DEFAULT_ACCOUNT
        self.conn.execute("INSERT OR IGNORE INTO account (name, bank) VALUES (?, ?)", (name, bank))
        self.conn.commit()
        return name

    def is_skipped(self, key):
        return self.conn.execute("SELECT 1 FROM skip WHERE dedupe_key = ?", (key,)).fetchone() is not None

    def delete(self, tx_id):
        row = self.conn.execute("SELECT dedupe_key FROM tx WHERE id = ?", (tx_id,)).fetchone()
        if row and row[0]:
            self.conn.execute("INSERT OR IGNORE INTO skip (dedupe_key) VALUES (?)", (row[0],))
        self.conn.execute("DELETE FROM tx WHERE id = ?", (tx_id,))
        self.conn.commit()

    def ignored_words(self):
        return [row[0] for row in self.conn.execute("SELECT word FROM ignore_word ORDER BY word")]

    def add_ignored_word(self, word):
        word = (word or "").strip()
        if word:
            self.conn.execute("INSERT OR IGNORE INTO ignore_word (word) VALUES (?)", (word,))
            self.conn.commit()

    def remove_ignored_word(self, word):
        self.conn.execute("DELETE FROM ignore_word WHERE word = ?", (word,))
        self.conn.commit()
