# Model evaluation report

Written 2026-12-25. Updated 2026-12-26 with E15. Gives full results for E12 to E15.
Rules for E12 to E14 were fixed in [decision 0004](decisions/0004-external-and-detection-protocol.md)
before the runs. Errors are in points of rated capacity. All sensor faults are **simulated**.

## In short

| Question | Answer |
|---|---|
| How accurate is SOH on unseen cells of the same dataset? | 3.98 points mean error, 24 cells |
| Do the intervals hold the truth? | 97.4% at 90% nominal, so they are wider than needed |
| Do the models work on other laboratories' cells? | **No**, on none of three |
| Why do they fail there? | Mostly a different discharge curve; for one cell also a voltage step in its test setup |
| Did any correction qualify for use? | **No.** Outside cells stay withheld |
| Are missing, stuck and noisy signals detected? | Yes, nearly all simulated cases |
| Are constant current errors detected? | **No.** Detection equals the false-alarm rate |
| Does the coherence audit help with those? | **No.** It noticed 1.4% of the silent errors |
| Can remaining life be shown? | No. The interval is too wide, so it is always withheld |

## Data

| Data | Use | Cells |
|---|---|---|
| ISU-ILCC, NMC/graphite, 0.25 Ah | Training and testing on held-out conditions | 24, 532 usable tests |
| Zhu et al., NCM, 3.5 Ah | External only, frozen models | 2 |
| CALCE CS2_8, LCO, 1.1 Ah | External only, frozen models | 1 |

Total download is 98.15 MB of the 100 MB limit. More datasets need the owner's approval.

## Fair baselines

| SOH model | Mean error | Coverage | Reference |
|---|---|---|---|
| Linear, in use | 3.98 | 97.4% | [E02, E07](results/step3.md) |
| Linear with learned residual | 3.98 | 97.4% | E07 |
| Gradient boosting | 3.42 | 98.2% | E07 |
| Random forest | 3.19 | 98.9% | E07, E11 |

Same folds, features and interval method for all. [Step 3](results/step3.md) explains why linear was
kept and why that choice is still open. No large neural network was trained.

## E12: a cell from CALCE

438 discharges of one cell at C/2, true SOH 0.80 to 1.10.

| Measure | Value |
|---|---|
| Mean error | 26.0 points |
| RMSE | 31.6 points |
| Bias | −3.0 points |
| Coverage of the 90% interval | 84.4% |
| Median half-width | 60.8 points, which is useless |
| Withheld by the battery rule | 100%: wrong chemistry, wrong size, no accuracy test |
| Withheld by the sensor and width checks alone | 100% |

The older checks rejected the cell partly for the wrong reasons, because this tester records in a
different rhythm. The battery rule gives the right reason.

Left out, with counts: 564 repeats of earlier log entries, 280 discharges that start below 4.0 V, 8
not complete, 5 not at C/2. The 280 make this a selected sample.

## E13: how good is detection?

Clean records are the negatives. Precision assumes equal numbers of clean and faulty records.

| Measure | Value |
|---|---|
| Sensor checks: false alarms on clean records | 2.8% |
| Any alarm, including interval width | 14.9% |
| Results withheld on clean records | 12.1% |
| Recall, all fault types and sizes | 64.2% |
| Precision, all faults | 95.8% |
| Recall when the fault puts the truth outside the interval | 77.5% |

The averages hide two groups:

| Fault family | Recall | Outside the interval among answered |
|---|---|---|
| Missing, stuck, noisy, spikes | About 100% | Few or none answered |
| Constant voltage error | 3.0% | 2.8% |
| **Constant current error** | **2.8%** | **15.2%** |
| **Wrong current scale** | **2.6%** | **15.2%** |
| Slow voltage drift | 2.7% | 6.8% |
| Slow current drift | 2.7–2.8% | 2.2–2.6% |

A recall of about 3% is what false alarms alone would give.

| Result | Clean | Faulty |
|---|---|---|
| Withheld | 12.1% | 58.8% |
| Mean error when answered | 3.73 | 4.74 |
| RMSE when answered | 4.91 | 6.32 |
| Truth outside the interval when answered | 2.4% | 5.8% |
| False confidence: share of **all** results shown as normal but wrong | 2.4% | 2.2% |

For the two current errors, false confidence is about 13%.

**Calibration on held-out clean cells**

| Nominal | 50% | 60% | 70% | 80% | 90% | 95% |
|---|---|---|---|---|---|---|
| Actual | 58.2% | 69.1% | 77.7% | 90.1% | 97.4% | 100%, infinite width |

With so few calibration cells, a 95% interval cannot be finite.

**Telling unfamiliar cells apart by interval width (AUROC, 1.0 is perfect):** Zhu 25 °C 0.994, Zhu
45 °C 0.932, CALCE 1.0. Three cells are case studies, not proof of general detection.

## E14: Prediction Coherence Audit

The audit compares a cell's accepted estimates with each other: impossible rises, sudden drops and
dates out of order.

| Measure | Value |
|---|---|
| False alarms on clean tests | 1.9% |
| Answered faulty tests noticed | 1.7% |
| Silent errors noticed | 1.4% of 3,461 |

**A negative result.** The intervals are so wide that wrong values still agree with each other. The
audit stays in the Passport as a check on dates and records. It never makes a result more trusted.

## E15: why the models fail outside

Exploratory. [Decision 0005](decisions/0005-external-failure-protocol.md) set the rule for product use
before the runs. Nothing met it, so **withholding stays**.

**What was ruled out.** Units, current signs and capacities agree with the publishers' own columns. No
battery is in both training and test data. A random split by rows would have looked better (2.8 against 3.3
points for the forest), which is why folds keep cells whole.

**What was found**

| Cause | Evidence |
|---|---|
| Different discharge curve | Share of capacity delivered between 4.0 and 3.6 V: ISU 53%, Zhu 25 °C 37%, Zhu 45 °C 42%. The Zhu cells differ in cathode, shape and rate (1C) |
| A step in CALCE's voltage | At half discharge the cell reads 3.57 V up to 2010-07-08 and 3.73 V from 2010-07-12, with little change in capacity. A contact or voltage offset fits; the true cause is unknown |
| Label differences | C/2 capacity is about 2 points below C/5 in ISU. Too small to explain the errors |

**Frozen models, mean error in points**

| Model | Zhu 25 °C | Zhu 45 °C | CALCE |
|---|---|---|---|
| Linear, in use | 37.2 | 10.4 | 26.0 |
| Physics only: window share | 28.0 | 19.7 | 30.0 |
| Linear with learned residual | 37.2 | 10.4 | 26.2 |
| Random forest | 23.1 | 23.3 | 14.9 |
| Gradient boosting | 23.2 | 22.8 | 13.1 |
| Linear after unlabelled alignment (CORAL) | 1,665 | 2,347 | 75 |
| Window share, scale learned on the other Zhu cell | 10.9 | 12.6 | |
| Always the training average | 3.1 | 2.7 | 4.2 |

The training average wins only because these cells happen to be near it. It would call every battery the
same. Alignment without labels made things far worse.

**With one capacity test of the same battery first**

| Data | Shifted linear | "Same as the last test" | Coverage |
|---|---|---|---|
| Zhu 25 °C | **1.6** | 4.1 | 100% |
| Zhu 45 °C | **2.6** | 5.8 | 100% |
| CALCE, all | 47.7 | **11.1** | 29% |
| CALCE before the step | 7.2 | **6.2** | |
| CALCE after the step | **2.7** | 6.2 | |
| ISU, held-out | 4.8 (3.9 without a reference) | 24.0 | |

One reference test helped where the voltage measurement stayed the same, and failed badly where it
changed. Three cells are case studies.

**Two checks that did not help**

- Watching for a voltage step between tests noticed a constant 50 mV error in 4.0% of cases, against 2.3%
  false alarms. It flagged 2 of 437 CALCE tests.
- **Interval width does not warn of a miss.** On our simulated faults its AUROC for a miss is 0.49 on clean
  data and 0.47 for current errors, where 0.5 is chance. A [2026 preprint](https://arxiv.org/abs/2611.06158)
  reports the same weakness. Width does flag unfamiliar cells (E13) and, weakly, large errors.

**What to do next:** test each battery's capacity once, measure voltage with four wires, and test this on at
least five cells ([protocol](battery-test-protocol.md)).

## Remaining life

Ridge regression has a mean error of 30 days, with an honest half-width of 157 days. The limit for
showing a number is 60, so all are withheld ([E08](results/step3.md)).

## What this does not show

- Accuracy for any vehicle, pack, other chemistry or other laboratory's cells.
- Behaviour with real failed sensors.
- A guarantee for a single battery. Coverage is an average over cells.
- That abstaining makes current-sensor errors safe. It does not. An independent current reference does.

## Repeat it

```
uv run python -m healthhalo fetch-calce
uv run python experiments/E12_calce/run.py --bundles artifacts/E02 --out artifacts/E12-again
uv run python experiments/E13_metrics/run.py --cases artifacts/E04 --bundles artifacts/E02 --out artifacts/E13-again
uv run python experiments/E14_coherence/run.py --cases artifacts/E04 --out artifacts/E14-again
uv run python experiments/E15_external_failure/run.py --cases artifacts/E04 --out artifacts/E15-again
```

The results are in [artifacts/](../artifacts/). CALCE states no licence, so its data is never
redistributed here.
