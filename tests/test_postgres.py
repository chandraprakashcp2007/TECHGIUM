"""PostgreSQL storage. The parts that need a server run when HEALTHHALO_TEST_DATABASE_URL is set."""

import pytest

from healthhalo.db import MIGRATIONS, Database
from healthhalo.postgres import TABLES, Postgres, schema, statement
from tests.conftest import TEST_DATABASE, empty_postgres

needs_server = pytest.mark.skipif(not TEST_DATABASE, reason="no PostgreSQL test server")


def test_statements_are_translated():
    assert statement("SELECT 1 FROM users WHERE username = ? OR phone_mac = ?") == (
        "SELECT 1 FROM users WHERE lower(username) = lower(%s) OR phone_mac = %s")  # fmt: skip
    done = statement("INSERT OR IGNORE INTO blocked_phones VALUES (?, ?)")
    assert done == "INSERT INTO blocked_phones VALUES (%s, %s) ON CONFLICT DO NOTHING"
    for sql in map(schema, MIGRATIONS):
        assert not [w for w in ("BLOB", " REAL", "NOCASE", " INTEGER", "x''") if w in sql]


def test_every_table_is_copied(tmp_path):
    db = Database(tmp_path / "a.db")
    found = {r["name"] for r in db.all("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert found == set(TABLES)
    db.close()


def test_unencrypted_connections_to_other_computers_are_refused():
    for url in ("postgresql://u:p@db.example/x?sslmode=disable", "https://u:p@db.example/x", "x"):
        with pytest.raises(ValueError) as e:
            Postgres(url)
        assert "u:p" not in str(e.value)


@pytest.fixture
def pg():
    db = empty_postgres()
    yield db
    db.close()


def add_user(db, name="Asha", mac="m"):
    return db.insert("INSERT INTO users (username, password_hash, phone_enc, phone_mac, phone_hint,"
                     " role, created_at) VALUES (?, 'h', ?, ?, '10', 'admin', 1.5)",
                     name, b"\x00\xff", mac)  # fmt: skip


@needs_server
def test_rows_come_back_with_the_same_types(pg):
    number = add_user(pg)
    r = pg.row("SELECT * FROM users WHERE username = ?", "ASHA")  # names ignore case
    assert (r["id"], r["phone_enc"], r["created_at"], r["totp_enc"]) == (
        number,
        b"\x00\xff",
        1.5,
        b"",
    )
    with pytest.raises(Exception, match="users_name"):
        add_user(pg, "asha", "other")
    assert pg.run("UPDATE users SET failures = 1 WHERE id = ?", number).rowcount == 1


@needs_server
def test_a_failed_transaction_leaves_nothing(pg):
    with pytest.raises(RuntimeError), pg.transaction():
        add_user(pg)
        with pg.transaction():
            pg.audit("inner")
        raise RuntimeError
    assert not pg.all("SELECT * FROM users") and not pg.all("SELECT * FROM audit")


@needs_server
def test_opening_again_keeps_the_data(pg):
    add_user(pg)
    again = Postgres(TEST_DATABASE)
    assert len(again.all("SELECT * FROM users")) == 1
    assert again.row("SELECT COUNT(*) AS n FROM schema_version")["n"] == len(MIGRATIONS)
    again.close()


@needs_server
def test_a_closed_connection_is_replaced(pg, monkeypatch):
    add_user(pg)
    me = pg.row("SELECT pg_backend_pid() AS pid")["pid"]
    other = Postgres(TEST_DATABASE)
    other.run("SELECT pg_terminate_backend(?)", me)  # what a sleeping database does
    other.close()
    monkeypatch.setattr("healthhalo.postgres.PING_AFTER_S", -1)
    assert len(pg.all("SELECT * FROM users")) == 1


@needs_server
def test_moving_from_sqlite_and_back(pg, tmp_path):
    old = Database(tmp_path / "old.db")
    user = add_user(old)
    old.run(
        "INSERT INTO chat (user_id, role, text, at) VALUES (?, 'user', 'பேட்டரி 100%?', 2)", user
    )
    old.close()
    before = (tmp_path / "old.db").read_bytes()
    assert pg.load(tmp_path / "old.db")["users"] == 1
    assert (tmp_path / "old.db").read_bytes() == before
    assert add_user(pg, "second", "m2") > user  # numbering continues
    with pytest.raises(ValueError, match="already holds data"):
        pg.load(tmp_path / "old.db")
    back = Database(pg.backup(tmp_path / "back.db"))
    assert [r["username"] for r in back.all("SELECT * FROM users ORDER BY id")] == [
        "Asha",
        "second",
    ]
    assert back.row("SELECT text FROM chat")["text"] == "பேட்டரி 100%?"
    assert back.row("SELECT phone_enc FROM users WHERE id = ?", user)["phone_enc"] == b"\x00\xff"
    back.close()
