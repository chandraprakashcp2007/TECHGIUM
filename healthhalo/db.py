"""SQLite storage. Migrations only add; each runs once, in order, inside a transaction."""

from __future__ import annotations

import shutil
import sqlite3
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from healthhalo.settings import Settings

MIGRATIONS = (
    """
    CREATE TABLE users (
        id INTEGER PRIMARY KEY,
        username TEXT NOT NULL UNIQUE COLLATE NOCASE,
        password_hash TEXT NOT NULL,
        phone_enc BLOB NOT NULL,          -- encrypted, needed to deliver messages
        phone_mac TEXT NOT NULL UNIQUE,   -- keyed hash, used for comparison
        phone_hint TEXT NOT NULL,         -- last two digits only
        role TEXT NOT NULL CHECK (role IN ('admin', 'engineer', 'viewer')),
        verified INTEGER NOT NULL DEFAULT 0,
        disabled INTEGER NOT NULL DEFAULT 0,
        failures INTEGER NOT NULL DEFAULT 0,
        locked_until REAL NOT NULL DEFAULT 0,
        language TEXT NOT NULL DEFAULT 'en',
        consent TEXT NOT NULL DEFAULT '{}',
        created_at REAL NOT NULL
    );
    CREATE TABLE sessions (
        token_hash TEXT PRIMARY KEY,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        csrf TEXT NOT NULL,
        created_at REAL NOT NULL,
        seen_at REAL NOT NULL,
        expires_at REAL NOT NULL
    );
    CREATE TABLE challenges (
        id_hash TEXT PRIMARY KEY,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        purpose TEXT NOT NULL CHECK (purpose IN ('login', 'reset')),
        code_mac TEXT NOT NULL,
        sent_at REAL NOT NULL,
        expires_at REAL NOT NULL,
        attempts INTEGER NOT NULL DEFAULT 0,
        used INTEGER NOT NULL DEFAULT 0
    );
    CREATE TABLE audit (
        id INTEGER PRIMARY KEY,
        at REAL NOT NULL,
        user_id INTEGER,
        action TEXT NOT NULL,
        detail TEXT NOT NULL DEFAULT ''
    );
    CREATE TABLE alerts (
        id INTEGER PRIMARY KEY,
        event_key TEXT NOT NULL,
        kind TEXT NOT NULL,
        severity TEXT NOT NULL,
        origin TEXT NOT NULL,
        battery TEXT NOT NULL,
        evidence TEXT NOT NULL,
        created_at REAL NOT NULL,
        last_seen REAL NOT NULL,
        count INTEGER NOT NULL DEFAULT 1,
        acknowledged_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
        acknowledged_at REAL,
        escalated INTEGER NOT NULL DEFAULT 0
    );
    CREATE INDEX alerts_key ON alerts(event_key, last_seen);
    CREATE TABLE deliveries (
        id INTEGER PRIMARY KEY,
        alert_id INTEGER NOT NULL REFERENCES alerts(id) ON DELETE CASCADE,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        channel TEXT NOT NULL,
        status TEXT NOT NULL,
        mode TEXT NOT NULL,
        attempts INTEGER NOT NULL DEFAULT 0,
        next_try REAL,
        consent INTEGER NOT NULL,
        detail TEXT NOT NULL DEFAULT '',
        at REAL NOT NULL,
        UNIQUE (alert_id, user_id, channel)
    );
    CREATE TABLE passport_events (
        id INTEGER PRIMARY KEY,
        battery TEXT NOT NULL,
        kind TEXT NOT NULL,
        happened_on TEXT NOT NULL,
        detail TEXT NOT NULL,
        user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
        at REAL NOT NULL
    );
    CREATE TABLE chat (
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        role TEXT NOT NULL,
        text TEXT NOT NULL,
        meta TEXT NOT NULL DEFAULT '{}',
        at REAL NOT NULL
    );
    """,
    """
    ALTER TABLE deliveries ADD COLUMN reference TEXT NOT NULL DEFAULT '';
    CREATE INDEX deliveries_reference ON deliveries(reference);
    ALTER TABLE challenges ADD COLUMN reference TEXT NOT NULL DEFAULT '';
    ALTER TABLE challenges ADD COLUMN delivery TEXT NOT NULL DEFAULT '';
    CREATE INDEX challenges_reference ON challenges(reference);
    CREATE INDEX challenges_sent ON challenges(sent_at);
    CREATE TABLE contacts (              -- people called when an account holder does not answer
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        name TEXT NOT NULL,
        phone_enc BLOB NOT NULL,
        phone_mac TEXT NOT NULL,
        phone_hint TEXT NOT NULL,
        language TEXT NOT NULL,
        code_mac TEXT NOT NULL,
        code_expires REAL NOT NULL,
        attempts INTEGER NOT NULL DEFAULT 0,
        confirmed_at REAL,               -- the contact gave the code, which is their consent
        created_at REAL NOT NULL,
        UNIQUE (user_id, phone_mac)
    );
    CREATE TABLE blocked_phones (        -- people who asked never to be contacted
        phone_mac TEXT PRIMARY KEY,
        at REAL NOT NULL
    );
    """,
    """
    ALTER TABLE users ADD COLUMN totp_enc BLOB NOT NULL DEFAULT x'';     -- encrypted app secret
    ALTER TABLE users ADD COLUMN totp_step INTEGER NOT NULL DEFAULT 0;   -- last code used
    ALTER TABLE users ADD COLUMN recovery_mac TEXT NOT NULL DEFAULT '';
    ALTER TABLE users ADD COLUMN enrol INTEGER NOT NULL DEFAULT 0;       -- set up the app again
    """,
    """
    ALTER TABLE users ADD COLUMN phone_proof TEXT NOT NULL DEFAULT '';   -- sms, demo, earlier or empty
    ALTER TABLE users ADD COLUMN invited INTEGER NOT NULL DEFAULT 0;     -- gave a valid invitation code
    ALTER TABLE users ADD COLUMN totp_new BLOB NOT NULL DEFAULT x'';     -- app secret not yet confirmed
    UPDATE users SET phone_proof = 'earlier' WHERE verified = 1 AND phone_hint <> '';
    """,
)


class Database:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._lock = threading.RLock()
        self._c = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._c.row_factory = sqlite3.Row
        self._c.execute("PRAGMA journal_mode=WAL")
        self._c.execute("PRAGMA foreign_keys=ON")
        self._migrate()

    def _migrate(self) -> None:
        version = self._c.execute("PRAGMA user_version").fetchone()[0]
        if version > len(MIGRATIONS):
            raise RuntimeError("the database was written by a newer version of HEALTHHALO")
        for k in range(version, len(MIGRATIONS)):
            self._c.executescript(f"BEGIN; {MIGRATIONS[k]} PRAGMA user_version={k + 1}; COMMIT;")

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with self._lock:
            if self._c.in_transaction:  # already inside one
                yield
                return
            self._c.execute("BEGIN IMMEDIATE")
            try:
                yield
            except BaseException:
                self._c.execute("ROLLBACK")
                raise
            self._c.execute("COMMIT")

    def run(self, sql: str, *args) -> sqlite3.Cursor:
        with self._lock:
            return self._c.execute(sql, args)

    def one(self, sql: str, *args) -> dict | None:
        with self._lock:
            row = self._c.execute(sql, args).fetchone()
        return dict(row) if row else None

    def row(self, sql: str, *args) -> dict:
        """Like one(), for a row that must exist."""
        found = self.one(sql, *args)
        if found is None:
            raise LookupError("an expected database row is missing")
        return found

    def insert(self, sql: str, *args) -> int:
        """The new row's number."""
        number = self.run(sql, *args).lastrowid
        if number is None:
            raise LookupError("the database did not store the row")
        return number

    def all(self, sql: str, *args) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._c.execute(sql, args).fetchall()]

    def audit(self, action: str, user_id: int | None = None, detail: str = "") -> None:
        """Never pass a password, code, token or phone number as detail."""
        self.run("INSERT INTO audit (at, user_id, action, detail) VALUES (?, ?, ?, ?)",
                 time.time(), user_id, action, detail)  # fmt: skip

    def backup(self, target: Path) -> Path:
        """A consistent copy, safe while the server runs."""
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            raise FileExistsError(target)
        with self._lock, sqlite3.connect(target) as copy:
            self._c.backup(copy)
            # The copy would inherit write-ahead logging, and then needs a writable folder to be read.
            copy.execute("PRAGMA journal_mode=DELETE")
        copy.close()
        return target

    @staticmethod
    def restore(source: Path, target: Path) -> Path | None:
        """Replace the database with a checked backup. The replaced file is kept beside it.

        Stop the server first.
        """
        log = source.with_name(source.name + "-wal")
        if log.exists() and log.stat().st_size:
            raise ValueError(f"{source} is in use or was not closed properly; make a backup first")
        # immutable: also readable from a folder without write permission
        with sqlite3.connect(f"{source.resolve().as_uri()}?immutable=1", uri=True) as c:
            healthy = c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            version = c.execute("PRAGMA user_version").fetchone()[0]
        c.close()
        if not healthy or not 0 < version <= len(MIGRATIONS):
            raise ValueError(f"{source} is not a usable HEALTHHALO backup")
        kept = None
        if target.exists():
            Database(target).close()  # opening merges any unfinished log into the file
            kept = target.with_name(f"{target.name}.before-restore-{int(time.time())}")
            target.rename(kept)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        return kept

    def close(self) -> None:
        with self._lock:
            self._c.close()


def connect(settings: Settings) -> Database:
    """PostgreSQL when an address is set, else the file in the data folder."""
    if settings.database_url:
        from healthhalo.postgres import Postgres

        return Postgres(settings.database_url)
    return Database(settings.data_dir / "healthhalo.db")
