"""Write a version 1 database holding an account, a note and a recent alert, to check that an upgrade keeps it.

    python scripts/old_database.py old.db G11C1

The account uses the secret key in ./.env, so the server started with that file can open it.
"""

import sqlite3
import sys
import time
from pathlib import Path

from healthhalo.auth import Auth
from healthhalo.db import MIGRATIONS, Database
from healthhalo.settings import Settings


def main():
    target = Path(sys.argv[1])
    lines = Path(".env").read_text(encoding="utf-8").splitlines()
    env = dict(line.strip().split("=", 1) for line in lines if "=" in line and line[0] != "#")
    helper = Database(target.with_suffix(".helper"))
    auth = Auth(helper, Settings(mode="production", data_dir=target.parent, env=env))
    number = "+919876543210"
    account = ("deploy-check", auth._hasher.hash("a-long-test-phrase"),
               auth._fernet.encrypt(number.encode()), auth._mac("phone", number), "10",
               time.time())  # fmt: skip
    helper.close()
    old = sqlite3.connect(target)
    old.executescript(f"{MIGRATIONS[0]} PRAGMA user_version=1;")
    old.execute("INSERT INTO users (username, password_hash, phone_enc, phone_mac, phone_hint,"
                " created_at, role, verified) VALUES (?, ?, ?, ?, ?, ?, 'admin', 1)", account)  # fmt: skip
    old.execute("INSERT INTO passport_events (battery, kind, happened_on, detail, user_id, at)"
                " VALUES (?, 'note', '2026-12-25', 'deploy check', 1, 1)", (sys.argv[2],))  # fmt: skip
    # The same event as the test alert. If it survives, a repeat is merged and sends no message.
    old.execute("INSERT INTO alerts (event_key, kind, severity, origin, battery, evidence,"
                " created_at, last_seen) VALUES ('test|CRITICAL|TEST|none', 'test', 'CRITICAL',"
                " 'TEST', 'none', '{}', ?, ?)", (time.time(), time.time()))  # fmt: skip
    old.commit()
    old.close()


if __name__ == "__main__":
    main()
