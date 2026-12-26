# Final project report

2026-12-26. For evaluators and future developers of HEALTHHALO.

## Summary

HEALTHHALO estimates battery health from laboratory recordings, checks the sensors, and withholds a
number when the evidence is weak. It explains why, raises alerts in English and Tamil, and answers
questions by text or voice. The code is public, all automated checks pass, and the production Docker
image works in CI.

**It is not complete.** No real SMS, phone call, circuit, battery or public website has been tested.
Those need accounts, parts or a laboratory that only the owner can provide.

The models fail on batteries from other laboratories. We now know much of the reason, but no correction met
the rule we set, so such batteries still get no number.

The main scientific result is a warning. Missing, stuck and noisy signals are nearly always caught. A
constant current error is not: detection equals the false-alarm rate, and about 13% of those cases
were shown as normal while wrong.

## What was added on 2026-12-26

| Area | Result |
|---|---|
| [Why outside cells fail](model-evaluation.md#e15-why-the-models-fail-outside) | Another discharge curve, and a voltage step in one cell's test setup. One capacity test per battery helped on two of three cells |
| Interval width | It does not predict which answers are wrong. This weakens one of our own assumptions |
| [References](research/README.md) | All 183 match their registry record. 58 read beyond the title; three findings count against our assumptions |
| TECHgium | TG0902122 is this project's entry number, on the public shortlist. No battery requirement is public |
| [Battery test protocol](battery-test-protocol.md) | Equipment, safety, uncertainty and record form |
| [Security review](security.md) | One high and two medium findings, all fixed or answered by an option |
| Sign-in by authenticator app | Works without an SMS provider. Approved by the owner for production |
| [Free hosting](free-hosting.md) | One pasted script sets up a server with HTTPS, daily checked backups, updates and rollback. Tested in CI on x86 and Arm |
| Type checking | 68 errors fixed at their cause; checked on every push |
| Calibration tool | Computes the firmware constants from meter readings |
| [Licence review](decisions/0006-licence.md) | Nothing shipped blocks an open licence. The owner must choose |

## What was added on 2026-12-25

| Area | Result |
|---|---|
| Battery rules | A battery with another chemistry or size, or without an accuracy test, gets no number |
| [Battery selection](battery-selection.md) | One protected NMC 18650 cell of 2.0 Ah, for a supervised laboratory |
| External check | A third outside cell, from CALCE. The models fail on it too |
| [Detection metrics](model-evaluation.md) | Recall, precision, calibration, false confidence |
| Prediction Coherence Audit | Built and tested. It hardly helps, and the report says so |
| SMS and calls | MSG91, Exotel and Twilio adapters, delivery reports, retries |
| Emergency contacts | Agree by code, called after the owner does not answer, can opt out for good |
| Release | Docker image, Render plan, CI on Linux and Windows, public repository |

## Results

| Result | Value | Source |
|---|---|---|
| SOH mean error, unseen cells of the same dataset | 3.98 points [3.4, 4.5] | E02, E07 |
| Coverage of the 90% interval | 97.4%; worst cell 82.6% | E02, E07 |
| Mean error on outside cells | 37.2, 10.4 and 26.0 points | E09, E12 |
| Share of outside results withheld | 100%, 98.8% and 100% | E09, E12 |
| Recall, all simulated faults | 64.2% at 2.8% false alarms | E13 |
| Recall, constant current error | 2.8% | E13 |
| Outside cells after one reference test | 1.6, 2.6 and 47.7 points | E15 |
| Interval width as a warning of a miss | AUROC 0.49, no better than chance | E15 |
| RUL half-width | 157 days, so always withheld | E08 |
| HALO AI questions understood | 51 of 58 | E10 |

Data: 24 ISU-ILCC cells (CC BY 4.0), two Zhu cells (CC BY 4.0), one CALCE cell (no licence stated, not
redistributed). Method and limits are in the [model evaluation](model-evaluation.md).

## Tests

See the [testing report](testing-report.md). Every push runs the tests on Linux and Windows, the browser
test, the Docker journey and the firmware build in [GitHub CI](https://github.com/chandraprakashcp2007/TECHGIUM/actions).

## Place in the research

Battery-health intervals, withholding and sensor-fault detection are all known. Two 2026 papers already
show that battery intervals can lose coverage without warning. A narrow question may still be open:
how often SOH systems that may abstain are silently wrong, by type and size of sensor fault. That is
**not confirmed**. See the [comparison](research-comparison.md).

## What is open

The [tracker](MASTER_IMPLEMENTATION_TRACKER.md) has the status of every area, and the steps to clear each
blocker. In short:

1. SMS provider, DLT registration, one real code and one real call.
2. An Oracle Cloud account for [free hosting](free-hosting.md), then deployment and checks.
3. Resistor bench with Arduino and Raspberry Pi.
4. Supervised laboratory test of the selected battery.
5. The rules of the next TECHgium round, which are behind a login.
6. Independent security review, native Tamil review, and a licence for the code.
