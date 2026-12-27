# HEALTHHALO

**Do EV battery-health prediction intervals and abstention mechanisms fail safely when battery
telemetry is corrupted, incomplete, unreliable, or shifted away from the training distribution?**

HEALTHHALO is a research project that tests whether battery State of Health (SOH) and Remaining
Useful Life (RUL) predictions stay trustworthy when their input data does not, and whether a
system can tell when it should refuse to answer.

> **Status: research prototype, runs on one computer.** Small models on 24 laboratory cells, with
> simulated sensor faults. No hardware or battery has been tested, and no real SMS or call has been
> sent. It is not a
> safety device, a certificate or a substitute for a physical battery test.

![Overview page](docs/screenshots/overview.png)

**Main finding.** Sensor checks catch dropouts, stuck values and noise. A wrong current scale can pass
every check while the health estimate is wrong. See the [model evaluation](docs/model-evaluation.md).

## What it does

- Estimates battery health with an interval, and **withholds the number** when the evidence is weak.
- Explains which sensor check fired, what else could explain it and what to inspect.
- HALO AI answers in English, Tamil and Tanglish from checked data, by text or voice.
- Records alerts with their origin, plays them in Tamil, and simulates SMS and calls in demo mode. Adapters for
  Indian and international providers are ready but have never sent anything real.
- Refuses to judge batteries it was not tested on. The models failed on all three outside cells we tried.
- Shows a drawn motorcycle and digital twin, seven printable reports and a benchmark of 95 simulated
  fault settings.

## Quick start

Requires [uv](https://docs.astral.sh/uv/), which installs Python 3.13 if it is missing.

```
uv sync                                  # install pinned dependencies
uv run python -m pytest                  # run the tests
uv run python -m healthhalo serve        # http://127.0.0.1:8765
```

Create an account; demo mode shows the sign-in code on the page. The first account becomes the
administrator. The prepared recordings and results are included, so all pages work at once.
Speech is optional: see [install.md](docs/install.md).

Commands use `python -m` because Windows Application Control can block generated `.exe` launchers.

## Reproduce

```
uv run python -m healthhalo fetch --dry-run            # show the selection and its size
uv run python -m healthhalo fetch                      # 83 MB, 24 cells of ISU-ILCC
uv run python -m healthhalo prepare                    # check hashes and build the cache
uv run python experiments/E02_baselines/run.py --out artifacts/E02
uv run python experiments/E04_battery_c/run.py --out artifacts/E04   # under 2 minutes
uv run python -m healthhalo fetch-external             # 11 MB, two cells
uv run python -m healthhalo fetch-calce                # 4 MB, one cell, no licence stated: local use only
uv run python experiments/E07_gate/run.py --out artifacts/E07        # about 1 minute
uv run python experiments/E08_rul/run.py --out artifacts/E08
uv run python experiments/E09_external/run.py --bundles artifacts/E02 --out artifacts/E09
```

E12 to E15 are described in the [model evaluation](docs/model-evaluation.md#repeat-it).

`fetch` stops before it passes 95 MB. The files unpack to about 590 MB. Runs never overwrite a
folder, so choose a new name to repeat one. The dashboard shows the newest run.

Synthetic files start with `SYNTHETIC_`, every row says `SYNTHETIC`, and every cell ID starts
with `SYN-`. The parameters are invented, so the data is for testing code only.

## What is here

| Path | Contents |
|---|---|
| [Final report](docs/final-report.md), [tracker](docs/MASTER_IMPLEMENTATION_TRACKER.md) | What was built, tested and left open |
| [Model evaluation](docs/model-evaluation.md); results of [step 2](docs/results/step2.md), [step 3](docs/results/step3.md) | Experiments, including negative results |
| [Battery selection](docs/battery-selection.md), [test protocol](docs/battery-test-protocol.md) | Which battery, why, and a safe test plan |
| [Limitations and known issues](docs/limitations.md) | Read this before using any number |
| [Research comparison](docs/research-comparison.md), [research plan](docs/research-plan.md), [search log](docs/research-search-log.md), [183 publications](docs/research/README.md) | Prior art, hypotheses, novelty status |
| [Architecture and database](docs/architecture.md), [API](docs/api.md), [AI models](docs/ai-models.md), [HALO AI](docs/assistant.md) | How it works |
| [Battery-C](docs/battery-c-taxonomy.md), [abstention policy](docs/abstention-policy.md), [maths audit](docs/maths-audit.md) | Method |
| [Data sources](docs/SOURCES.md), [synthetic data](docs/synthetic-data-spec.md), [reproducibility](docs/reproducibility.md) | Data and run rules |
| [Hardware](docs/hardware.md), [hardware test report](docs/hardware-test-report.md) | Wiring, firmware, calibration. Not physically validated |
| [Install, back up, roll back](docs/install.md), [free hosting](docs/free-hosting.md) or [Render and Neon](docs/render-neon.md), [pages on Vercel](docs/vercel.md), [production deployment](docs/deployment.md), [troubleshooting](docs/troubleshooting.md), [security](docs/security.md), [testing](docs/testing-report.md) | Operation |
| [User manual](docs/user-manual.md), [administrator manual](docs/admin-manual.md), [demo script](docs/demo-script.md) | For people using it |
| [Sample reports](docs/examples/) | Made from dataset recordings and one simulated fault |
| [Decisions](docs/decisions/) | Research protocols and why the main question was chosen |

## Data and licences

The prepared recordings in `data/processed/isu_ilcc_rpt` come from ISU-ILCC (CC BY 4.0); see its
[attribution](data/processed/isu_ilcc_rpt/ATTRIBUTION.txt). No licence has been chosen for HEALTHHALO's
own code yet, so other people have no permission to reuse it. See [third-party material](THIRD-PARTY.md) and the
[options](docs/decisions/0006-licence.md).
