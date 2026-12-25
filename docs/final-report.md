# Final project report

2026-12-25. For evaluators and future developers of HEALTHHALO.

## Summary

HEALTHHALO now runs as one connected local application. It estimates battery health from laboratory
recordings, checks the sensors, withholds weak predictions, explains why, raises alerts in English and
Tamil, and answers questions by text or voice. It works with recorded and synthetic data. **No
physical hardware, real SMS, real call or public deployment has been tested.**

The main scientific result is a warning: a wrong current scale can pass every default check. At a 20%
error, 45% of the simulated cases were silently wrong. Remaining-life numbers are never shown, because
their honest interval is too wide.

## Before and after

| Area | After step 2 | Now |
|---|---|---|
| SOH, intervals, abstention, Battery-C | Working | Kept; results byte-identical |
| Dashboard | 8 pages, open to anyone at the computer | 24 pages after sign-in, including the first 8 |
| Models tested | 4 | 6, plus a learned risk score (no gain) |
| RUL | None | Three methods; always withheld |
| External data | None | Two cells from another laboratory; models do not transfer |
| TrustCore, RootCause, history check, Passport | None | Working |
| Accounts, roles, one-time codes | None | Working in demo mode |
| Alerts | None | In app, browser, simulated SMS, e-mail and call |
| Tamil | None | Alerts, HALO AI, speech in and out |
| Assistant | Rules only | HALO AI, prepared answers from tools |
| Opening film and digital twin | None | Drawn in 3D, labelled as illustration |
| Firmware | Voltage and current by analogue pins | Second sketch with INA219, DS18B20, NTC. Uncompiled |
| Reports | 1 | 7 |
| Tests | 129 | 215, plus 76 browser checks |

## Evidence for the models

Dataset: ISU-ILCC, CC BY 4.0, 24 of 251 cells, 532 usable tests. External: two NCM cells, CC BY 4.0.

| Result | Value | Run |
|---|---|---|
| SOH mean error, cells never seen | 3.98 points [3.4, 4.5] | E02, E07 |
| Coverage of the 90% interval, clean data | 97.4%; worst cell 82.6% | E02, E07 |
| Silent interval misses at 20% current gain error | 45% | E04 |
| RUL mean error, and half-width needed | 30 days; 157 days | E08 |
| External cells: estimates withheld | 100% and 98.8% | E09 |
| HALO AI questions understood | 51 of 58 | E10 |

Details: [step 2](results/step2.md), [step 3](results/step3.md), [AI models](ai-models.md),
[comparison with earlier work](research-comparison.md).

## Status by topic

| Topic | Status |
|---|---|
| Hardware | **DESIGNED — NOT PHYSICALLY VALIDATED.** [Ten tests](hardware-test-report.md) are waiting |
| One-time codes | Work in demo mode, shown on screen. Production refuses sign-in without a provider |
| SMS and calls | Adapter tested against a fake provider. Nothing was ever sent |
| Tamil voice | Works locally. Synthetic speech only; texts not reviewed by a native speaker |
| HALO AI | Works without a language model. The optional model connection was tested with a fake server |
| Security | Automated checks pass. No independent audit. See [security](security.md) |
| Local deployment | Tested. See [install](install.md) |
| Production | **Not ready.** See below |

## Before production

1. SMS provider, DLT registration and a real delivery test.
2. TLS proxy, first Docker build, independent security and privacy review.
3. Speech voices with a commercial licence, if it is a product.
4. Hardware tests, then an engineered and supervised battery measuring system.
5. More cells, an independent dataset and real sensor-fault data.
6. Native Tamil review.

## Incomplete stages

| Stage | Missing | Waiting for |
|---|---|---|
| 3 and 15, research | Library and patent search; independent data | Library access; approval for a larger download |
| 8, codes | Real SMS | Owner's provider account |
| 9, alerts | Real calls | Owner's provider account and consent |
| 12, hardware | Everything physical | Parts and a computer that may run the Arduino tools |
| 17, deployment | Docker build, public deployment | Docker; authorisation |

## Acceptance checklist

| # | Criterion | Result | Proof |
|---|---|---|---|
| 1 | Existing functions preserved | Met | Step 2 tests pass; runs identical |
| 2 | Battery-health pipeline end to end | Met | Browser test; `/api/full` |
| 3 | SOH and RUL evaluation reproducible | Met | E02, E07, E08 repeated |
| 4 | Uncertainty and abstention correct | Met | Tests with planted faults |
| 5 | Sensor reliability monitoring | Met, with known blind spots | TrustCore; live-fault test |
| 6 | Battery-C reproducible | Met | E04 repeated |
| 7 | Dashboard uses backend data | Met | Browser test |
| 8 | Simulated data labelled | Met | Origin on alerts, HALO, reports, twin |
| 9 | Secure authentication | Met locally | [Security report](security.md) |
| 10 | Demo codes | Met | Browser test |
| 11 | Real codes | **Open** | No eligible provider without the owner's sign-up |
| 12 | Tamil voice alerts | Met | Speech tests; Alerts page |
| 13 | Demo phone call | Met | Shown as SIMULATED CALL |
| 14 | Real call | **Open** | Not available and not authorised |
| 15 | HALO AI with grounded data | Met | E10 and abstention tests |
| 16 | Voice notes and speech | Met with synthetic speech | Browser test with recorded audio |
| 17 | Model and licence checks | Met | [AI models](ai-models.md) |
| 18 | Hardware communication | Met in software | Mock device and fake port |
| 19 | Physical validation evidenced separately | **Open** | Separate report exists; no row run |
| 20 | Opening film and visuals | Met | [Screenshots](screenshots/) |
| 21 | Security and privacy checks | Met locally | 15 planted faults; OSV check |
| 22 | Automated regression tests | Met | [Testing report](testing-report.md) |
| 23 | Documentation | Met | [README](../README.md) |
| 24 | Local deployment | Met | Smoke test |
| 25 | Public deployment prepared, not performed | Partly met | Files and guide exist; Docker never built |

**21 met, 1 partly met, 3 open.** The open items need an account, parts or permission that only the
owner can give.
