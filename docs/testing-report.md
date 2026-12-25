# Testing report

Date: 2026-12-25. Windows 11, Python 3.13, Edge. All tests were written and run by the developer.

## Result

| Test | Result |
|---|---|
| Automated tests | **215 of 215 pass** |
| Same tests in a clean copy with a fresh install | 212 pass, 3 skipped (speech models not in the copy) |
| Browser test, 24 pages, wide and phone size | **76 of 76 checks pass** |
| Planted faults, step 3 | 15 of 15 stopped after 2 missing tests were added |
| Planted faults, step 2 | 13 of 13 caught |
| Experiments repeated with the final code | E02, E04, E07, E08, E09 byte-identical |
| Local deployment smoke test, demo and production mode | 8 of 8 each |
| Known vulnerabilities in 43 packages and three.js | None listed in OSV |
| Code style (Ruff) | No findings |

## What is covered

| Area | Examples |
|---|---|
| Data | Checksums, broken records, leakage-safe folds, download budget, unsourced facts refused |
| Models | Hand-worked features and RUL, saved models reload, interval limits |
| Abstention | A rejected number is absent from API, history, passport, reports, chat and speech text |
| Battery-C | Each fault changes what it should, severity order, same seed gives the same result |
| Accounts and codes | Every rule in the [security report](security.md) |
| API | Every private route refuses visitors; roles; CSRF; size limits; floods |
| Alerts | Consent, withdrawal, repeats, retries, escalation, call limit, simulated label, Tamil text |
| HALO AI | 58 questions, three languages, instructions in questions, private history, fake language model |
| Voice | Number wording, bad files, silence, Tamil and English round trip with synthetic speech |
| Hardware (mock) | Damaged lines, lost lines, restart, reconnection, self-test failure, firmware format |
| Operation | Backup, restore, bad backup, error count, settings, secret scan |
| Browser | Film, skip, sign-up, wrong code, all pages, Tamil chat, microphone (recorded file), live fault, reduced motion, phone width, contrast, labels, no outside requests |

## Speed on the development laptop

| Action | Median |
|---|---|
| Full assessment with evidence | 8 ms |
| HALO AI answer | 8 ms |
| New Tamil sentence spoken | 0.55 s |
| Short Tamil recording recognised | 0.07 s, first time 0.8 s |
| Eight clients at once | 134 assessments a second |
| Opening film ready | About 2 s in a headless browser |
| Server memory with Tamil speech loaded | 690 MB |

## Problems found and fixed

- Two accounts waiting for a code could both become administrator.
- A live page kept asking for data after sign-out.
- Tamil answers contained English reasons that the Tamil voice cannot read.
- A claim about random-forest intervals was wrong. It was tested (E11) and corrected.
- Tests were missing for withheld values in history and for the 60-day RUL limit.

## Not tested

Physical hardware, compiled firmware, Raspberry Pi, real SMS, calls and e-mail, a real language model,
Docker, public deployment, real voices, screen readers, browsers other than Edge, real phones, and
long running times. See [limitations](limitations.md).

## Run the tests

```
uv run python -m pytest
uv run python scripts/smoke.py            # server must be running
node tests/browser/ui.mjs http://127.0.0.1:8765 output-folder   # Node 22+, empty data folder
```
