# Step 3 results: adaptive models, RUL, external cells, assistant

**Exploratory.** Rules were fixed in [decision 0003](../decisions/0003-step3-protocol.md) before the
runs. The code was not committed at the time, so that order is stated, not provable. All sensor faults are
simulated. The 24 ISU-ILCC cells were already used in [step 2](step2.md); only E09 uses new cells.

Brackets are 95% bootstrap intervals over cells. SOH errors are in points of rated capacity.
Runs E02, E04, E07, E08 and E09 were repeated with the final code and gave byte-identical metrics.

## In short

| Question | Answer |
|---|---|
| Does a learned residual on the physics baseline help? | No |
| Do tree models beat linear on clean data? | Yes, by 0.6 to 0.8 points. Linear was kept, but the choice is open |
| Does a learned risk score beat a plain interval-width limit? | No |
| Does a cell's own history expose current-sensor errors? | Partly, and only large, new ones |
| Can RUL be given? | Not at the 60-day limit. Every RUL number is withheld |
| Do the models work on another laboratory's cells? | No. The gate withheld nearly all of them |

## E07: models on clean held-out cells

Run `E07-20261225T142417Z-9baf08`.

| Model | Mean error | Difference from linear | Coverage | Worst cell |
|---|---|---|---|---|
| **Linear, in use** | 3.98 | | 97.4% | 82.6% |
| Linear with learned residual | 3.98 | 0.00 | 97.4% | 82.6% |
| Gradient boosting | 3.42 | −0.57 [−1.01, −0.14] | 98.2% | 87.5% |
| Random forest | 3.19 | −0.80 [−1.23, −0.37] | 98.9% | 87.0% |

The protocol allows a new model only if its error is clearly lower **and** its interval widens on
unfamiliar input. E11 below tests the second condition.

## E11: which intervals widen on unfamiliar cells?

Run after the protocol, on the two external cells of E09. "Confidently wrong" means the truth is
outside the interval while the interval is narrow enough to pass the width limit.

| Model | Half-width at home | 25 °C cell | 45 °C cell | Confidently wrong, 25 °C | 45 °C |
|---|---|---|---|---|---|
| **Linear** | 12.7 | 22.8 | 17.9 | 0% | 8.9% |
| Gradient boosting | 13.4 | 12.9 | 12.9 | 100% | 100% |
| Random forest | 11.8 | 23.4 | 20.9 | 0% | 23.6% |

Boosting fails the condition. **The forest passes it**, so by the letter of the protocol it could
replace linear. Linear was kept because the forest was confidently wrong more often on the 45 °C
cell. That reason was found after seeing the data, on two cells, so the choice is still open. A larger
external test should decide it.

## E07: learned risk gate

Each fault family was left out of training when it was tested. At the same share of normal answers
(28.9%), silent errors above 10 points were 3.06% with the learned score and 2.44% with the width
limit: difference +0.62 points [−0.46, +1.63]. **Not an improvement, so not adopted.**

A second comparison, chosen after the protocol, matched both at 85% normal answers on clean data. The
learned score had fewer silent errors on clean records (−2.3 points [−4.5, −0.6]) but not clearly on
faulty ones (−0.6 [−2.6, 1.1]). This is a lead for later work, not a result.

## E07: history check

The estimate is compared with the line through the cell's last three estimates. The fault starts at
the current test.

- False alarms on clean tests: 4.6% [0.4, 11.4].
- Largest simulated current errors (bias of 10% of the 1C current, gain of 20%): 32% found.
- One level lower: 8 to 10%. Below that it is no better than false alarms.

It is shown as evidence in RootCause. It does not change the decision.

## E08: remaining useful life

Days of the same laboratory cycling until 80% of rated capacity. 22 of 24 cells reached 80%; two are
censored and excluded, which can bias the result towards shorter lives. 288 tests.

| Method | Mean error, days | Median 90% half-width, days |
|---|---|---|
| **Ridge regression** | 30.4 [23.2, 38.4] | 157 |
| Average lifetime | 55.0 [40.0, 71.0] | 155 |
| Straight-line trend | 57.5 [43.6, 73.3] | 231 |

Intervals exist for 172 tests; the others had too few calibration cells. The limit for showing a
number is 60 days either side, so the gate answered **0%**. The ridge interval covered 99.3%, so it is
wider than it needs to be. With 8 calibration cells it cannot be much tighter.

## E09: two cells from another laboratory

Zhu et al. NCM 18650 cells, 1C discharge, frozen step 2 models.

| Cell | Cycles | True SOH | Mean error | Coverage | Withheld |
|---|---|---|---|---|---|
| 25 °C | 192 | 0.84–0.92 | 37.2 | 0.8% | 100% |
| 45 °C | 200 | 0.85–0.94 | 10.4 | 87.8% | 98.8% |

The models do not transfer. Withholding was the wanted result, but the reasons were partly
incidental: the gap and interval checks fired on every record because this laboratory's logger
samples differently. A check on discharge rate, now available in TrustCore, would reject all of them
for a better reason. Two cells are a case study. They validate nothing about accuracy.

## E10: does HALO AI understand questions?

58 questions written by the developer, not used as examples. Nothing was tuned on them. Speech is
synthetic, so results with real people will be worse.

| Input | Correct topic | Character error |
|---|---|---|
| Written, all | 51 of 58 | |
| Written English, Tamil, Tanglish | 33 of 36, 12 of 15, 6 of 7 | |
| Spoken English (synthetic voice) | 32 of 36 | 9.4% |
| Spoken Tamil (synthetic voice) | 10 of 12 | 4.2% |

A wrong topic gives an answer to another question. It cannot give an invented number.

## What is still not shown

- Behaviour with real failed sensors, real vehicles, packs, or other chemistries.
- Any accuracy claim outside 24 cells of one dataset.
- That the frozen protocol came first, because nothing was committed at the time.
