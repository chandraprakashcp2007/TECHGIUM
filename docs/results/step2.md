# Step 2 pilot results

**Exploratory.** 24 laboratory cells from one dataset, simulated faults, no external test. The code
was not committed when it ran, so the numbers are provisional. Rules were fixed in
[decision 0002](../decisions/0002-step2-protocol.md).

| Kind of evidence | Where |
|---|---|
| Measured battery data | Clean ISU-ILCC recordings and C/5 capacity labels; three broken records |
| Simulated faults on real recordings | Everything under Battery-C |
| Synthetic | Mock bench in Live telemetry; `SYN-` files |
| Unverified | Any claim about real failed sensors, vehicles, other chemistries or novelty |

Brackets are 95% bootstrap intervals over cells. SOH is measured capacity over rated capacity.

## Clean data

Run `E02-20261225T140038Z-fe5e59`, 532 records. Each cell is predicted by a model that never saw it.

| Model | Mean absolute error | Coverage (target 90%) | Worst cell | Median half-width |
|---|---|---|---|---|
| Mean, ignores input | 0.144 [0.128, 0.158] | 97.5% | 86% | 0.438 |
| Window charge ratio (physics) | 0.054 [0.044, 0.064] | 98.4% | 78% | 0.181 |
| **Linear, used by the gate** | 0.040 [0.034, 0.045] | 97.4% | 83% | 0.127 |
| Random forest | 0.032 [0.027, 0.036] | 98.9% | 87% | 0.118 |

- Linear is used because it is transparent and its interval widens on unfamiliar input. The forest
  was more accurate. Gradient boosting was left out: 10 training cells per fold do not justify it.
- The linear model is weaker on aged cells: 0.030 error at SOH 0.8 and above, 0.071 from 0.6 to 0.8,
  0.072 below 0.6.
- Average coverage is above target, while the worst cell is below it. Intervals are too wide for
  most cells and too narrow for a few.
- The voltage window was picked after seeing its correlation with SOH on all cells, so these errors
  are slightly optimistic.

## Battery-C

Run `E04-20261225T140228Z-429873`: 151,620 corrupted cases from 19 fault variants, 5 severities and
3 seeds. Every variant and severity counts equally, which is not how often faults occur in use.

### Detection

On clean records the default checks raise a false alarm 2.8% [0, 8.3] of the time.

| Group | Result |
|---|---|
| Dropout, gaps, stuck voltage, noise, spikes, downsampling, resolution loss, timestamps | Recall 87% to 100% |
| Sudden offsets | Recall 93% to 100%, except a 5 mV voltage step (4%) |
| Voltage clipping, voltage delay | Missed when mild, detected when severe |
| **Constant bias, current gain, slow drift** | Recall 2% to 4%, no better than the false-alarm rate |

- At the largest current bias (10% of 1C) and gain error (20%), interval coverage fell to 42% and
  45%. About 46% of records were answered as normal with the truth outside the interval.
- Comparing with the known test current exposed both faults completely. A laboratory or charger can
  do that; a driving vehicle usually cannot. It raised clean false alarms to 8.5% [0, 21]. It did
  not solve voltage faults.
- Random dropouts and timestamp errors were always flagged but never harmed the estimate, so the checks also
  reject usable data.

Precision, for equal numbers of clean and faulty records, is about 97% for the detected groups and
about 50%, the same as guessing, for the missed ones. Recall varied by at most 0.5 points between
seeds.

### Policies on corrupted records

| Policy | Answered | Silent interval miss | Silent error above 0.10 |
|---|---|---|---|
| Always answer | 97% | 5.1% | 13.7% |
| Interval width only | 73% | 3.8% | 7.0% |
| Sensor quality only | 50% | 2.4% | 5.0% |
| Both (default) | 41% | 2.2% | 3.8% |
| Both, test current known | 28% | 0.5% | 1.0% |

"Answered" includes answers with a warning. "Silent" counts only answers without one. On clean
records the default gate answers 88%.

### Hypotheses

| ID | Pilot result |
|---|---|
| H1: coverage is lost within sourced sensor limits | **Not supported.** Coverage stayed at 97-98% there. It fell below 90% only at larger, unsourced levels |
| H2: gain and bias faults are more silent than dropout and stuck faults | Supported |
| H3: interval width alone does not control error | Supported for some faults |
| H4: sensor checks lower silent failure at the same answer rate | **Not supported.** With 28.9% answered as normal in both cases, a tighter width limit left 2.4% silent large errors and the combined gate 3.8% (difference -1.4 points [-2.3, -0.4]) |
| H5: the policy transfers to another dataset | Not tested |

No correction was made for multiple comparisons.

### Evidence grades

Mean absolute error was 0.051 for grade B, 0.039 for C and 0.070 for D. B was worse than C, so **a
grade describes data quality, not accuracy**.

### Real broken records

Three published records have about 90% repeated timestamps. The gate abstained on all three. Three
cases of one defect do not show how it handles real sensor failures in general.

## Prior art

US patent 10,365,331 B2 (Volvo) already covers withholding a battery-health value when conditions are
unsuitable. Abstention, conformal intervals and corruption benchmarks are not new either. The
candidate contribution is narrower: measuring which realistic telemetry faults make battery-health
intervals and abstention fail silently. That claim still depends on a library search of paywalled
papers and patents, which has not been done.
