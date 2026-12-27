"""The same storage on PostgreSQL, for hosts whose own disk does not survive a restart.

It takes the statements written for SQLite in db.py. The few differences are translated here, and
the tests run the same account and alert journeys on both.
"""

from __future__ import annotations

import re
import ssl
import tempfile
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import pg8000.dbapi

from healthhalo.db import MIGRATIONS, Database

PING_AFTER_S = 20  # a free database sleeps when idle and closes its connections
WRITERS, UPDATES = 7_310_001, 7_310_002  # advisory locks, arbitrary numbers
TABLES = ("users", "sessions", "challenges", "audit", "alerts", "deliveries", "passport_events",
          "chat", "contacts", "blocked_phones")  # fmt: skip


def schema(sql: str) -> str:
    """A migration in PostgreSQL's words."""
    sql = re.sub(r"--[^\n]*", "", sql)
    sql = sql.replace("INTEGER PRIMARY KEY", "BIGSERIAL PRIMARY KEY")
    sql = re.sub(r"\bINTEGER\b", "BIGINT", sql)
    sql = re.sub(r"\bREAL\b", "DOUBLE PRECISION", sql)
    sql = re.sub(r"\bBLOB\b", "BYTEA", sql).replace("x''", "''")
    if "UNIQUE COLLATE NOCASE" in sql:
        sql = sql.replace(" UNIQUE COLLATE NOCASE", "")
        sql += "; CREATE UNIQUE INDEX users_name ON users (lower(username));"
    return sql


def statement(sql: str) -> str:
    sql = sql.replace("x''", "''")
    sql = re.sub(r"\busername = \?", "lower(username) = lower(?)", sql)
    if "INSERT OR IGNORE INTO" in sql:
        sql = sql.replace("INSERT OR IGNORE INTO", "INSERT INTO") + " ON CONFLICT DO NOTHING"
    return sql.replace("%", "%%").replace("?", "%s")


class Postgres(Database):
    """One connection, one writer at a time, like the SQLite file."""

    def __init__(self, url: str):
        site = urlsplit(url)
        if site.scheme not in ("postgres", "postgresql") or not site.hostname or not site.username:
            raise ValueError(
                "the database address must look like postgresql://user:password@host/name"
            )
        local = site.hostname in ("127.0.0.1", "localhost", "postgres")
        plain = parse_qs(site.query).get("sslmode") == ["disable"]
        if plain and not local:
            raise ValueError("a database on another computer needs an encrypted connection")
        self._target = {
            "user": unquote(site.username), "password": unquote(site.password or ""),
            "host": site.hostname, "port": site.port or 5432,
            "database": site.path.lstrip("/") or "postgres", "timeout": 30,
            "ssl_context": None if plain else ssl.create_default_context(),
        }  # fmt: skip
        self._lock = threading.RLock()
        self._inside = False
        self._used = 0.0
        self._pg: pg8000.dbapi.Connection | None = None
        self._migrate()

    # --- connection ---------------------------------------------------------------------------

    def _connect(self) -> pg8000.dbapi.Connection:
        for wait in (1, 3, 6, None):  # a sleeping database needs a moment
            try:
                made = pg8000.dbapi.connect(**self._target)
                made.autocommit = True
                return made
            except (OSError, pg8000.dbapi.InterfaceError):
                if wait is None:
                    raise ConnectionError("the database cannot be reached") from None
                time.sleep(wait)
        raise ConnectionError("the database cannot be reached")

    def _drop(self) -> None:
        old, self._pg, self._inside = self._pg, None, False
        try:
            if old:
                old.close()
        except Exception:  # it was already broken
            pass

    def _ready(self) -> pg8000.dbapi.Connection:
        """Test an idle connection before use, so that no write ever has to be repeated blindly."""
        if self._pg and not self._inside and time.monotonic() - self._used > PING_AFTER_S:
            try:
                self._pg.cursor().execute("SELECT 1")
            except Exception:
                self._drop()
        if self._pg is None:
            if self._inside:
                raise ConnectionError("the connection was lost during a transaction")
            self._pg = self._connect()
        self._used = time.monotonic()
        return self._pg

    def _execute(self, sql: str, args: tuple = ()):
        c = self._ready().cursor()
        try:
            c.execute(sql, args)
        except (OSError, pg8000.dbapi.InterfaceError):
            self._drop()
            raise ConnectionError("the database connection was lost") from None
        return c

    # --- the same interface as Database ---------------------------------------------------------

    def _migrate(self) -> None:
        with self.transaction():
            self._execute(f"SELECT pg_advisory_xact_lock({UPDATES})")
            self._execute("CREATE TABLE IF NOT EXISTS schema_version (version BIGINT NOT NULL)")
            row = self.one("SELECT MAX(version) AS version FROM schema_version")
            version = (row and row["version"]) or 0
            if version > len(MIGRATIONS):
                raise RuntimeError("the database was written by a newer version of HEALTHHALO")
            for k in range(version, len(MIGRATIONS)):
                for part in schema(MIGRATIONS[k]).split(";"):
                    if part.strip():
                        self._execute(part)
                self._execute("INSERT INTO schema_version VALUES (%s)", (k + 1,))

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with self._lock:
            if self._inside:  # already inside one
                yield
                return
            self._execute("BEGIN")
            self._inside = True
            try:
                self._execute(f"SELECT pg_advisory_xact_lock({WRITERS})")
                yield
                self._execute("COMMIT")
            except BaseException:
                try:
                    if self._pg:
                        self._execute("ROLLBACK")
                except Exception:
                    self._drop()
                raise
            finally:
                self._inside = False

    def run(self, sql: str, *args):
        with self._lock:
            return self._execute(statement(sql), args)

    def insert(self, sql: str, *args) -> int:
        with self._lock:
            return int(self._execute(statement(sql) + " RETURNING id", args).fetchone()[0])

    def all(self, sql: str, *args) -> list[dict]:
        with self._lock:
            c = self._execute(statement(sql), args)
            names = [d[0] for d in c.description]
            return [dict(zip(names, r, strict=True)) for r in c.fetchall()]

    def one(self, sql: str, *args) -> dict | None:
        found = self.all(sql, *args)
        return found[0] if found else None

    def backup(self, target: Path) -> Path:
        """A complete SQLite file. It can be opened on any computer and loaded again."""
        if target.exists():
            raise FileExistsError(target)
        with self._lock, self.transaction():
            rows = {t: self.all(f"SELECT * FROM {t}") for t in TABLES}
        part = target.with_name(target.name + ".part")
        copy = Database(part)
        with copy.transaction():
            for table, items in rows.items():
                for r in items:
                    marks = ", ".join("?" * len(r))
                    copy.run(f"INSERT INTO {table} ({', '.join(r)}) VALUES ({marks})", *r.values())
        copy.run("PRAGMA wal_checkpoint(TRUNCATE)")
        copy.run("PRAGMA journal_mode=DELETE")
        copy.close()
        return part.rename(target)

    def load(self, source: Path) -> dict[str, int]:
        """Move a SQLite database or backup into this one. Refused unless this one is empty."""
        with tempfile.TemporaryDirectory() as folder:  # the file itself is only read
            copy = Path(folder) / "source.db"
            Database.restore(source, copy)
            return self._load(copy)

    def _load(self, source: Path) -> dict[str, int]:
        old = Database(source)
        try:
            with self.transaction():
                if any(self.one(f"SELECT 1 AS n FROM {t} LIMIT 1") for t in TABLES):
                    raise ValueError("the target database already holds data; nothing was changed")
                counts = {}
                for t in TABLES:
                    items = old.all(f"SELECT * FROM {t}")
                    for r in items:
                        marks = ", ".join("?" * len(r))
                        self.run(f"INSERT INTO {t} ({', '.join(r)}) VALUES ({marks})", *r.values())
                    counts[t] = len(items)
                    if items and "id" in items[0]:
                        top = max(r["id"] for r in items)
                        self._execute(
                            f"SELECT setval(pg_get_serial_sequence('{t}', 'id'), {int(top)})"
                        )
                return counts
        finally:
            old.close()

    def close(self) -> None:
        with self._lock:
            self._drop()
