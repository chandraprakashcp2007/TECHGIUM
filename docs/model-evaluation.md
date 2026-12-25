# Model evaluation report

Written 2026-12-25. Covers all experiments and gives full results for E12 to E14.
Rules for E12 to E14 were fixed in [decision 0004](decisions/0004-external-and-detection-protocol.md)
before the runs. Errors are in points of rated capacity. All sensor faults are **simulated**.

## In short

| Question | Answer |
|---|---|
| How accurate is SOH on unseen cells of the same dataset? | 3.98 points mean error, 24 cells |
| Do the intervals hold the truth? | 97.4% at 90% nominal, so they are wider than needed |
| Do the models work on other laboratories' cells? | **No**, on none of three |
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
```

The results are in [artifacts/](../artifacts/). CALCE states no licence, so its data is never
redistributed here.
