"""Synthetic discharges in the publisher's file format. Invented numbers, for testing code only."""

import json
import os
from types import SimpleNamespace

import numpy as np
import pytest
from fastapi.testclient import TestClient

from healthhalo import isu, pipeline
from healthhalo.gate import GateConfig
from healthhalo.manifest import sha256, write_manifest
from healthhalo.server import create_app
from healthhalo.service import Service
from healthhalo.settings import Settings

BROKEN = ("G3C1", 0)  # repeated timestamps, as found in the real files
SKIPPED = ("G4C1", 1)  # empty lists, as the publisher marks a skipped test


def discharge(soh, rng, broken=False):
    t = np.arange(0, soh * isu.RATED_AH / 0.125 * 3600, 10.0)
    x = t / t[-1]
    bend = 0.05 + 0.02 * soh + rng.normal(0, 0.002)
    v = 4.18 - 0.95 * x + bend * np.sin(2 * np.pi * x) + rng.normal(0, 0.0002, len(t))
    if broken:
        t = np.floor(t / 100) * 100
    return t, v, -0.125 + rng.normal(0, 0.00005, len(t))


@pytest.fixture(scope="session")
def raw(tmp_path_factory):
    path = tmp_path_factory.mktemp("raw")
    rng = np.random.default_rng(0)
    files = []
    for g in range(1, 25):
        cell = f"G{g}C1"
        trace, label, starts = {"t": [], "V": [], "I": []}, [], []
        for rpt in range(5):
            start = np.datetime64("2020-01-01T00:00:00.000") + np.timedelta64(7 * rpt, "D")
            starts.append(str(start))
            if (cell, rpt) == SKIPPED:
                label.append([])
                for k in trace:
                    trace[k].append([])
                continue
            soh = 1.05 - 0.07 * rpt + rng.normal(0, 0.03)
            t, v, i = discharge(soh, rng, (cell, rpt) == BROKEN)
            label.append(soh * isu.RATED_AH)
            trace["t"].append([str(start + np.timedelta64(int(a * 1000), "ms")) for a in t])
            trace["V"].append(v.tolist())
            trace["I"].append(i.tolist())
        body = {"QV_discharge_C_2": trace, "capacity_discharge_C_5": label,
                "start_stop_time": {"start": starts}}  # fmt: skip
        (path / f"{cell}.json").write_text(json.dumps(json.dumps(body)), encoding="utf-8")
        files.append({"file": f"{cell}.json", "sha256": sha256(path / f"{cell}.json")})
    (path / "SOURCE.json").write_text(json.dumps({"files": files}), encoding="utf-8")
    return path


@pytest.fixture(scope="session")
def processed(raw, tmp_path_factory):
    out = tmp_path_factory.mktemp("processed")
    isu.prepare(raw, out)
    return out


@pytest.fixture(scope="session")
def fitted(processed):
    records, config = isu.load(processed), GateConfig()
    splits = pipeline.folds(records)
    return SimpleNamespace(records=records, config=config, splits=splits,
                           bundles=[pipeline.fit(records, s, config) for s in splits])  # fmt: skip


@pytest.fixture(scope="session")
def service(fitted, processed, tmp_path_factory):
    artifacts = tmp_path_factory.mktemp("artifacts")
    run = artifacts / "E02"
    run.mkdir()
    (run / "bundles.json").write_text(json.dumps([b.to_dict() for b in fitted.bundles]))
    (run / "metrics.json").write_text("{}")
    write_manifest(run, experiment_id="E02", seed=0, config=fitted.config.model_dump(),
                   is_synthetic=True, inputs=[], limitations=["test fixture"])  # fmt: skip
    made = Service(artifacts, processed)
    assert not made.problem
    return made


PERSON = {
    "username": "tester",
    "password": "correct-horse-9",
    "country": "+91",
    "phone": "9876543210",
}


def sign_in(c, person=PERSON):
    """Register through the public API, as a person would, and keep the security token."""
    first = c.post("/api/auth/register", json=person)
    assert first.status_code == 200, first.text
    body = {"challenge": first.json()["challenge"], "code": first.json()["demo_code"]}
    user = c.post("/api/auth/verify", json=body).json()
    c.headers["x-csrf-token"] = user["csrf"]
    return user


@pytest.fixture
def settings(tmp_path):
    return Settings(data_dir=tmp_path / "app")


@pytest.fixture
def visitor(service, settings):
    """A browser that has not signed in."""
    with TestClient(create_app(service, settings)) as c:
        yield c
    service.session = None


@pytest.fixture
def client(visitor):
    """Signed in as the first account, which is the administrator in demo mode."""
    sign_in(visitor)
    return visitor


# --- the same tests on PostgreSQL -------------------------------------------------------------
# HEALTHHALO_TEST_DATABASE_URL must name a database that ends in _test: it is emptied for each test.

TEST_DATABASE = os.environ.get("HEALTHHALO_TEST_DATABASE_URL", "")


def empty_postgres():
    from urllib.parse import urlsplit

    from healthhalo.postgres import Postgres

    assert urlsplit(TEST_DATABASE).path.endswith("_test"), "refusing to empty another database"
    db = Postgres.__new__(Postgres)
    db._migrate = lambda: None
    db.__init__(TEST_DATABASE)
    db._execute("DROP SCHEMA public CASCADE")
    db._execute("CREATE SCHEMA public")
    db.close()
    return Postgres(TEST_DATABASE)


def make_db(path):
    """The storage under test: a SQLite file, or PostgreSQL when the variable is set."""
    from healthhalo.db import Database

    return empty_postgres() if TEST_DATABASE else Database(path)


@pytest.fixture(autouse=True)
def app_storage(monkeypatch):
    if TEST_DATABASE:
        monkeypatch.setattr("healthhalo.api.connect", lambda _settings: empty_postgres())
