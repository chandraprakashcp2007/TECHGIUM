"""Command line: `uv run python -m healthhalo`."""

from __future__ import annotations

import argparse
import logging
import os
import sqlite3
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from healthhalo import isu, registry
from healthhalo.simulate import SynthConfig, generate, write


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="healthhalo", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    synth = sub.add_parser("synth", help="generate SYNTHETIC ageing data")
    synth.add_argument("--out", type=Path, required=True)
    synth.add_argument("--seed", type=int, required=True)
    sub.add_parser("datasets", help="show dataset verification status")
    fetch = sub.add_parser("fetch", help="download the 24-cell ISU-ILCC subset (83 MB)")
    fetch.add_argument("--dry-run", action="store_true", help="show the selection only")
    sub.add_parser("prepare", help="verify and convert the downloaded cells")
    sub.add_parser("fetch-external", help="download two external NCM cells (11 MB)")
    sub.add_parser("fetch-calce", help="download one CALCE cell for local evaluation (4.4 MB)")
    sub.add_parser("webhook-urls", help="addresses to enter at the message providers")
    again = sub.add_parser("reset-authenticator", help="let a user set up the app again")
    again.add_argument("username")
    calibration = sub.add_parser("calibrate", help="fit sensor gain and offset from meter readings")
    calibration.add_argument("--file", type=Path, required=True)
    sub.add_parser("voice-models", help="download the optional local speech models (500 MB)")
    backup = sub.add_parser("backup", help="copy the application database")
    backup.add_argument("--out", type=Path, required=True)
    restore = sub.add_parser("restore", help="put a database backup back; stop the server first")
    restore.add_argument("--file", type=Path, required=True)
    serve = sub.add_parser("serve", help="run the dashboard, on this machine only by default")
    serve.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8765)))
    serve.add_argument("--host", default="127.0.0.1", help="other addresses need production mode")
    args = parser.parse_args(argv)
    if args.command in ("serve", "backup", "restore"):
        os.umask(0o077)  # databases, backups, logs and recordings: readable by their owner only

    if args.command == "synth":
        try:
            path = write(generate(SynthConfig(seed=args.seed)), args.out)
        except FileExistsError as e:
            parser.error(str(e))
        print(f"Wrote SYNTHETIC data (not real measurements). Manifest: {path}")
    elif args.command == "fetch":
        from healthhalo.fetch import fetch as run

        try:
            done = run(isu.RAW, n_conditions=24, seed=20261225, dry_run=args.dry_run)
        except FileExistsError:
            parser.error(f"{isu.RAW} already exists; nothing was downloaded")
        print(f"{len(done['cells'])} cells, {done['planned_bytes'] / 1e6:.1f} MB compressed")
    elif args.command == "prepare":
        table = isu.prepare()
        bad = int((table["quarantine"] != "").sum())
        print(f"{len(table)} tests from {table['cell_id'].nunique()} cells; {bad} quarantined")
    elif args.command == "serve":
        import uvicorn

        from healthhalo.server import create_app
        from healthhalo.settings import Settings

        settings = Settings.load()
        if args.host not in ("127.0.0.1", "localhost") and settings.demo:
            parser.error("demo mode shows sign-in codes on screen, so it only runs on 127.0.0.1")
        try:
            app = create_app(settings=settings)
        except (RuntimeError, ValueError) as e:
            parser.error(str(e))
        log = settings.data_dir / "logs" / "healthhalo.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(log, maxBytes=1_000_000, backupCount=5, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
        logging.getLogger().addHandler(handler)
        print(f"Dashboard: http://{args.host}:{args.port} ({settings.mode} mode)")
        if settings.env.get("HEALTHHALO_LOG_STDOUT") == "1":  # hosting services collect stdout
            logging.getLogger().addHandler(console := logging.StreamHandler(sys.stdout))
            console.setFormatter(handler.formatter)
        # X-Forwarded-For is believed only from these addresses. Anyone else could fake it.
        uvicorn.run(app, host=args.host, port=args.port, log_config=None, access_log=False,
                    server_header=False, proxy_headers=True, timeout_graceful_shutdown=10,
                    forwarded_allow_ips=settings.env.get("HEALTHHALO_PROXIES", "127.0.0.1"))  # fmt: skip
    elif args.command == "fetch-external":
        from healthhalo import zhu

        try:
            done = zhu.fetch()
        except FileExistsError:
            parser.error(f"{zhu.RAW} already exists; nothing was downloaded")
        print(f"{len(done['files'])} cells, {done['bytes_transferred'] / 1e6:.1f} MB")
    elif args.command == "fetch-calce":
        from healthhalo import calce

        print(f"{calce.fetch()['bytes_transferred'] / 1e6:.1f} MB")
    elif args.command == "webhook-urls":
        from healthhalo.auth import Auth
        from healthhalo.db import connect
        from healthhalo.settings import Settings

        settings = Settings.load()
        if not settings.public_url:
            parser.error("set HEALTHHALO_PUBLIC_URL first")
        db = connect(settings)
        auth = Auth(db, settings)
        for name in ("msg91", "exotel"):
            print(f"{name}: {settings.public_url}/api/webhooks/{name}?key={auth.webhook_key(name)}")
        print(f"twilio: {settings.public_url}/api/webhooks/twilio (signed by Twilio)")
        db.close()
    elif args.command == "reset-authenticator":
        from healthhalo.auth import Auth
        from healthhalo.db import connect
        from healthhalo.settings import Settings

        settings = Settings.load()
        db = connect(settings)
        known = Auth(db, settings).enrol_again(args.username)
        db.close()
        if not known:
            parser.error("there is no confirmed account with this name")
        print("The next sign-in with the correct password shows a new key for the app.")
    elif args.command == "calibrate":
        from healthhalo.calibrate import report

        try:
            print(report(args.file))
        except (ValueError, OSError) as e:
            parser.error(str(e))
    elif args.command == "voice-models":
        from healthhalo.voice import download

        download()
    elif args.command == "restore":
        from healthhalo.db import Database
        from healthhalo.settings import Settings

        settings = Settings.load()
        if settings.database_url:
            from healthhalo.postgres import Postgres

            try:
                moved = Postgres(settings.database_url).load(args.file)
            except (ValueError, OSError, sqlite3.Error) as e:
                parser.error(str(e))
            print("Loaded: " + ", ".join(f"{n} {t}" for t, n in moved.items() if n))
            return 0
        try:
            kept = Database.restore(args.file, settings.data_dir / "healthhalo.db")
        except (ValueError, OSError, sqlite3.Error) as e:
            parser.error(str(e))
        print(f"Restored. The earlier database is {kept}" if kept else "Restored.")
    elif args.command == "backup":
        from healthhalo.db import connect
        from healthhalo.settings import Settings

        settings = Settings.load()
        source = settings.data_dir / "healthhalo.db"
        if not settings.database_url and not source.exists():
            parser.error(f"{source} does not exist")
        db = connect(settings)
        print(db.backup(args.out))
        db.close()
    else:
        for d in registry.load():
            unknown = [k for k, f in d.facts.items() if f.value == registry.UNKNOWN]
            print(f"{d.id}  tier {d.tier}  download={d.download}  role: {d.proposed_role}")
            print(f"  unknown: {', '.join(sorted(unknown)) or 'none'}")
    return 0
