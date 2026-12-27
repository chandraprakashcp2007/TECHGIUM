# Testing report

Date: 2026-12-26. Windows 11, Python 3.13, Edge. All tests were written and run by the developer.

## Result

| Test | Result |
|---|---|
| Automated tests | 279 of 279 passed on 2026-12-26. Since then Windows blocks one scikit-learn file here, so the full set runs in CI |
| Same tests in a fresh clone with a fresh install | 276 pass, 3 skipped (speech models are not in the repository) |
| Production journeys, on this computer | 18 of 18 checks each: stand-in SMS provider, sign-in by app, and a version 1 database after its upgrade |
| App sign-in in a browser, wide and phone size | 11 of 11 checks |
| Planted faults, step 5 | 11 of 11 stopped, one of them by a second safeguard |
| Browser test, 24 pages, wide and phone size | **76 of 76 checks pass** |
| Same browser test without 3D support | 73 of 76. The three 3D checks fail as expected; the page says that the browser cannot show 3D |
| Planted faults, step 4 | 12 of 12 stopped after 2 missing tests were added |
| Planted faults, step 3 | 15 of 15 stopped after 2 missing tests were added |
| Planted faults, step 2 | 13 of 13 caught |
| Experiments repeated with the final code | E02 and E08 byte-identical; E04, E07 and E09 at the end of step 3 |
| GitHub CI: Linux and Windows tests, browser, Docker, firmware | See the newest [run](https://github.com/chandraprakashcp2007/TECHGIUM/actions). Each lists its numbers as notices |
| Docker image in CI | Built; no secrets inside; refuses to start without a key; full journey; restart keeps data; recovers from a kill; restores a backup; upgrades an old database; sign-in by app |
| Local deployment smoke test, demo and production mode, step 3 | 8 of 8 each |
| Known vulnerabilities in 43 packages and three.js | None listed in OSV |
| Real Neon database (PostgreSQL 18), on a temporary branch | Pass: 5 storage tests, 2 sign-in tests, 1 contact and alert test, first start beside Neon's own tables, pooled and direct address |
| Visitor sign-up in a browser: no invitation, DEMO OTP, recovery key | 18 of 18 |
| Experiment E15 run twice | Byte-identical |
| Type check of the Python code (mypy) | No issues in 46 files. 68 errors were fixed at their cause. Runs in CI only, because this computer blocks the tool |
| Server setup in CI, on x86 and on Arm | 108 of 108 checks each: HTTPS journey, killed program, stopped proxy, restore, update, rollback, pages on another site |
| Pages on another site, in a browser, with a stand-in for Vercel | 14 of 14: app sign-in, dashboard, refresh, sign-out |
| Real Vercel: pages, headers, hidden files, forwarding to a test server | Pass. **Not tested there: sign-in and data**, because no server is online |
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
| Sign-in by app | Published test values, one use per code, daily stop, recovery key, invitation, unsafe settings refused |
| Providers | Request format, delivery reports, forged reports refused, retries, permanent opt-out, with a stand-in |
| Batteries | Other chemistry or size gives no number anywhere |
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

- On Vercel, an invisible line break in the secret made every request fail. The build now refuses such a value.
- Unsafe addresses for a separate frontend were accepted, because the check stood in code that never ran. A new
  test found it before release.
- A backup could not be restored from a folder without write permission. Backups are now one complete file, and
  a database that is still in use is refused as a backup.
- The server's HTTPS proxy looked for its settings in the wrong folder and did not start. Health checks now
  include the proxy.
- The production check sometimes looked for an SMS before the alert worker had sent it. It now waits, and
  also checks that no second message follows.
- In production, a stranger could register the administrator's name first and become administrator.
- A new test could run for ever when the limit it checks was missing. It now stops.
- Two accounts waiting for a code could both become administrator.
- A live page kept asking for data after sign-out.
- Tamil answers contained English reasons that the Tamil voice cannot read.
- The sign-up form offered countries the server refused.
- Contact invitations were not counted in the daily limit for codes, so they could run up a bill.
- A contact's opt-out could have locked out an account with the same number.
- On devices below 20 frames a second the opening film ran in slow motion and delayed sign-in. Found by CI.
- New documents made HALO AI answer unrelated questions. A passage must now hold half of the question's
  words.
- A claim about random-forest intervals was wrong. It was tested (E11) and corrected.
- Tests were missing for withheld values in history and for the 60-day RUL limit.

## Not tested

The page's JavaScript has no type checker; the browser test covers it. Physical hardware, any battery, Raspberry Pi, real SMS, calls and e-mail, a real language model, public
deployment, real voices, screen readers, browsers other than Edge, real phones, and
long running times. See [limitations](limitations.md).

## Run the tests

```
uv run python -m pytest
uv run python scripts/smoke.py            # server must be running
node tests/browser/ui.mjs http://127.0.0.1:8765 output-folder   # Node 22+, empty data folder
```
