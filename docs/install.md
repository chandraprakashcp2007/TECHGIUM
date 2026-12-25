# Installation, deployment and rollback

## Install on one computer

Needs Windows 10/11, macOS or Linux, about 2 GB of disk, and [uv](https://docs.astral.sh/uv/).

The repository already holds the prepared recordings and results, so `uv sync` and the start script are
enough to look around. The other lines repeat the work from the published data.

```
uv sync --extra voice                       # leave out "--extra voice" for no speech
uv run python -m healthhalo fetch           # 83 MB of battery recordings
uv run python -m healthhalo prepare
uv run python -m healthhalo fetch-external  # 11 MB, optional
uv run python -m healthhalo fetch-calce     # 4 MB, optional, local use only
uv run python -m healthhalo voice-models    # 500 MB, optional
uv run python experiments/E02_baselines/run.py --out artifacts/E02
uv run python experiments/E04_battery_c/run.py --out artifacts/E04
uv run python experiments/E07_gate/run.py --out artifacts/E07
uv run python experiments/E08_rul/run.py --out artifacts/E08
uv run python experiments/E09_external/run.py --bundles artifacts/E02 --out artifacts/E09
```

Start with `powershell -File scripts/start.ps1` or `sh scripts/start.sh`, then open
<http://127.0.0.1:8765>. The first account becomes the administrator.

## Check it

```
uv run python scripts/smoke.py
```

`GET /api/health` answers `{"status": "ok"}` and suits any monitoring tool. Errors go to
`data/app/logs/healthhalo.log` (five files of 1 MB). The Admin page counts them.

## Settings

Copy [.env.example](../.env.example) to `.env`. The start scripts read it. Alert rules are in
[config/alerts.yaml](../config/alerts.yaml), and gate limits in
[config/gate.yaml](../config/gate.yaml).

## Production

See [deployment.md](deployment.md) for Docker, Render, SMS and call providers. Problems are covered in
[troubleshooting.md](troubleshooting.md).

## Back up, restore, roll back

```
uv run python -m healthhalo backup --out backups/before-update.db   # safe while running
uv run python -m healthhalo restore --file backups/before-update.db # stop the server first
```

Restore checks the file and keeps the replaced database beside it. The secret key is not in the
database backup; keep `HEALTHHALO_SECRET_KEY`, or `data/app/secret.key` in demo mode, separately.

To roll back an update: stop the server, restore the earlier program folder, run `uv sync`, restore
the database backup, start, and run the smoke test. A newer database is refused by an older program.
The state before this work is in `backups/baseline-step2-20261225.tgz`.
