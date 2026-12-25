# Research plan

Status on 2026-12-25: a pilot on 24 cells has run, and its results are
[here](results/step2.md). It supported H2 and H3, did not support H1 at sensor limits, did not
support H4, and did not test H5. Prior art is still preliminary.
[Step 3](results/step3.md) then tested a better gate (no gain), RUL (always withheld) and two external
cells (no transfer). [research-comparison.md](research-comparison.md) compares each feature with
earlier work.

**Question.** Do EV battery-health prediction intervals and abstention mechanisms fail safely when
telemetry is corrupted, incomplete, unreliable, or shifted away from the training distribution?

**Failing safely** means that when an input is bad, the system either still gives an interval that
contains the truth, or refuses. **Silent failure** is the opposite: it answers, and it is wrong.

## Why this is hard: some faults may be invisible

Capacity is charge, and charge is current summed over time. If a current sensor reads 3% high, a
charge-counting estimator reports capacity 3% high. The trace can still look smooth and complete,
so nothing in it obviously signals a fault. A missing block of data is easy to notice.

The flagship therefore should not assume that sensor-quality checks can catch every fault. Mapping
which faults are loud and which are silent is the main expected contribution.

## Hypotheses

Each can be shown false. Thresholds marked OPEN must be fixed before any test data is examined.

| ID | Hypothesis | Rejected if |
|---|---|---|
| H1 | Intervals calibrated on clean data lose coverage under corruption within sourced sensor limits. | Condition-level coverage stays within OPEN points of nominal for every family |
| H2 | Gain and bias faults have a higher silent-failure rate than dropout and stuck faults of equal effect on error. | The difference in silent-failure rate has a confidence interval that includes or falls below 0 |
| H3 | Abstaining on interval width alone does not control error under corruption. | Error among accepted cases stays under the OPEN tolerance for every family |
| H4 | Adding sensor-quality evidence lowers silent failure at the same acceptance rate. | No reduction at matched acceptance |
| H5 | A policy tuned on ISU-ILCC keeps its error level on UConn-ILCC. | Accepted-case error exceeds the tolerance on UConn-ILCC |

A negative result on H4 or H5 is still publishable and must be reported.

## Contributions and closest work

Reading depth matters: **full** = relevant sections of the full text read, **abstract** = abstract
only, **snippet** = search summary only. "Confidence" is confidence that the stated difference is new.

### C1. Safe-failure evaluation of battery-health intervals and abstention (flagship)

- **Closest work.**
  - [Liu 2026, arXiv 2610.41696](https://arxiv.org/abs/2610.41696) (full): conformal SOH intervals
    on 124 LFP cells. Pooled coverage 0.875-0.906 while the worst cell is covered 0.1-2% of the
    time. Includes a deferral rule, which never triggered. Studies cell, batch and laboratory shift.
  - [Wang et al. 2025, RESS 262](https://ideas.repec.org/a/eee/reensy/v262y2025ics0951832025003783.html)
    (abstract): conformal RUL intervals with missing and partially faulty sensor data. The abstract
    does not mention batteries or abstention.
  - [Volvo, US 10,365,331](https://patents.google.com/patent/US10365331B2/en) (abstract, claim 1):
    calculates SOH only after voltage, current and temperature pass set criteria. **Withholding SOH
    because inputs are unreliable is therefore not new.**
  - [Honda, US 12,379,424](https://patents.google.com/patent/US12379424B2/en) (abstract, claims):
    weights a deterioration index by an estimated reliability.
  - [Eatron, US 12,092,699](https://patents.google.com/patent/US12092699B1/en) (abstract, claim 1):
    confidence score for an SOH value.
  - [Physics-informed SP-LSTM](https://www.mdpi.com/2313-0105/12/5/176) (snippet): SOH point error
    rises sharply with 1% voltage noise. No interval coverage reported in the snippet.
- **Already exists.** Conformal SOH intervals, deferral, SOH reliability gates, noise tests of point
  error, and intervals under missing sensor data.
- **Unresolved, as far as found.** Measured silent-failure rates for battery SOH across several
  physically scaled fault types, with coverage and abstention evaluated together.
- **Proposed difference.** The evaluation, not a new conformal method and not the idea of abstaining.
- **Hypotheses.** H1-H5.
- **Data.** ISU-ILCC, then UConn-ILCC.
- **Known limits.** Laboratory cells, injected faults, NMC/graphite only, no pack effects.
- **Novelty confidence: low to medium.** General web search only; several key papers read in abstract.

### C2. Battery-C benchmark

- **Closest work.** [MuViS-C, arXiv 2609.18396](https://arxiv.org/abs/2609.18396) (full): ten sensor
  failure modes, 20 severities, nine datasets, open source. Its battery task is state of **charge**.
  Severities are in standard deviations, one channel is corrupted at a time, and robustness is
  measured by point error only.
- **Already exists.** The corruption-benchmark method, most fault types, and code for them.
- **Unresolved.** Battery-health targets, physical units, timing faults, coverage and abstention.
- **Proposed difference.** Faults in volts, amps and seconds tied to sensor documents; SOH and RUL
  targets; interval and abstention metrics.
- **Hypothesis.** Model rankings under physical-unit faults differ from rankings under
  standard-deviation faults. Rejected if rank order agrees within bootstrap error.
- **Data.** ISU-ILCC, UConn-ILCC. **Metrics.** See experiment design.
- **Known limits.** Severity realism depends on finding sources; many are still missing.
- **Novelty confidence: medium for the battery-specific scope, none for the method.** Consider
  contributing to MuViS-C instead of a rival benchmark.

### C3. Sensor-quality evidence and grading

- **Closest work.** [Sandia battery false-data detection](https://www.sandia.gov/research/publications/details/detection-of-false-data-injection-attacks-in-battery-stacks-using-physics-b-2022-01-01/)
  (snippet); GB/T 32960.4-2025 data-quality rates (snippet); the patents above.
- **Already exists.** Fault detectors, residual checks and reliability scores.
- **Unresolved.** Whether a grade fitted to downstream error carries over to another dataset.
- **Proposed difference.** Grades defined by measured effect on health error, checked externally.
- **Hypothesis.** Grade order predicts error order on UConn-ILCC. Rejected if it does not.
- **Data.** ISU-ILCC to fit, UConn-ILCC to check. **Design.** Fit on calibration conditions only.
- **Metrics.** Detection and false-alarm rates per fault, rank correlation of grade and error.
- **Known limits.** Cannot reveal faults that leave no trace. Detection is not proof of fraud.
- **Novelty confidence: unknown.** No dedicated search yet.

### C4. Certificate and consistent abstention across channels

- **Closest work.** [AVILOO](https://aviloo.com/en/aviloo-certified) and
  [Bosch](https://www.bosch-mobility.com/media/global/solutions/mobility-services/battery-in-the-cloud/usage-certificate/uc_demo_0725_neutral.pdf)
  certificates (snippets); [Proof-Carrying Numbers](https://arxiv.org/abs/2509.06902) (snippet).
- **Already exists.** Battery-health certificates and numeric verification for language models.
- **Proposed difference.** Engineering: a rejected value is absent from the object channels read.
- **Hypothesis.** No channel emits a health number for a rejected case in a red-team set. Rejected by
  one leak. **Data.** Synthetic cases. **Metric.** Leak count over attempts.
- **Known limits.** An unrecognised project document, not a certification.
- **Novelty confidence: low.** Present as engineering.

### C5. Coherence audit (supporting module)

- **Closest work.** [Augenblick and Rabin 2021](https://faculty.haas.berkeley.edu/ned/AugenblickRabin_MovementUncertainty.pdf)
  (snippet): expected belief movement equals uncertainty reduction.
  [Foster and Stine 2021](https://arxiv.org/abs/2105.06834) (abstract): martingale checks on forecast
  sequences. [Wilkinson and Ferro 2026](https://arxiv.org/abs/2606.31621) (abstract): calibration
  tests for forecast sequences.
  [PHM Society](https://papers.phmsociety.org/index.php/phme/article/view/5055) (snippet): RUL
  evaluation without run-to-failure data.
- **Already exists.** The core identity and tests.
- **Proposed difference.** Application to battery RUL with censoring, survivor and EOL changes handled.
- **Hypothesis.** The audit detects lagging RUL models at a controlled false-alarm rate. Rejected if
  size exceeds nominal under condition-level clustering.
- **Data.** Synthetic oracle first. **Metrics.** Size and power. **Limits.** See
  [maths-audit.md](maths-audit.md).
- **Novelty confidence: none for the identity, low for the application.**

## Experiment design

1. **Label.** C/5 RPT capacity divided by rated capacity. ISU-ILCC defines EOL as 80% of rated. The
   same definition is applied to UConn-ILCC, whatever its own stopping point.
2. **Split.** By test condition, never by row or cell. 63 conditions: about 32 train, 15 calibrate,
   16 test. UConn-ILCC stays sealed until the analysis is frozen.
3. **Models.** Last-value baseline, ridge, gradient boosting. Nothing larger without a reason.
4. **Intervals.** Split conformal by condition, and one model-based alternative.
5. **Policies.** Never abstain; width only; sensor quality only; both.
6. **Corruption.** Applied to test inputs only, never to labels. See
   [battery-c-taxonomy.md](battery-c-taxonomy.md).
7. **Analysis.** Bootstrap over conditions. Family-wise correction across fault families.

| Metric | Definition |
|---|---|
| Silent-failure rate | Share of all cases that are accepted with absolute error above the tolerance |
| Accepted-case error risk | Share of accepted cases with error above the tolerance |
| Acceptance rate | Share answered; always shown beside the two metrics above |
| Coverage | Pooled, per condition, and worst condition |
| Interval width, MAE | Against clean data |

A policy that refuses everything has no silent failures, so silent failure is never reported alone.

## What the sample size can support

Cells in one condition are correlated, so the condition is the independent unit.

- With 16 test conditions and **zero** failures, the 95% upper bound on failure risk is 17%.
- A 5% claim needs 59 independent units with zero failures; a 10% claim needs 29.
- UConn-ILCC has 11 conditions, giving a bound of 24% at best.

**So a "risk below 5%" guarantee is out of reach with this split.** The study can compare policies
under paired corruption, which is a more powerful design, and must not promise a low absolute risk.
Repeated cross-validation over all 63 conditions tightens estimates, but its folds are not independent.

## Novelty status of the original candidates

Labels follow Part 3.3 of the brief. All are preliminary.

| ID | Candidate | Status |
|---|---|---|
| N01 | Coherence audit | Partially established |
| N02 | Variance-budget diagnostic | Contradicted as a new idea |
| N03 | Battery-C | Partially established |
| N04 | Label-uncertainty floor | Partially established |
| N05 | Risk-controlled abstention | Partially established |
| N06 | Next-diagnostic selection | Partially established |
| N07 | Evidence grades fitted to error | Not searched |
| N08 | Battery health certificate | Established as a product |
| N09 | Quantization forensics | Unclear |
| N10 | Tamper checks | Partially established |
| N11 | Counterfeit fingerprinting | Partially established |
| N12 | Usage-based warranty | Partially established |
| N13, N14 | Rider attribution, causal advice | Partially established |
| N15 | Telemetry privacy | Partially established |
| N16 | Tamil and Hindi uncertainty wording | Potential gap |
| N17 | Numeric firewall | Partially established |
| N18 | Black-box auditor | Unclear |

## Prior-art verification still to do

In order. Until 1-3 are done, no document may call the flagship novel.

1. Read in full: Wang et al. 2025, the SP-LSTM paper, and
   [BEM-SOH, arXiv 2612.17076](https://arxiv.org/abs/2612.17076).
2. Search IEEE Xplore, Scopus, ScienceDirect, SpringerLink and Google Scholar. Needs library access.
   Core string: `(battery OR lithium-ion) AND ("state of health" OR "remaining useful life") AND
   (corrupt* OR fault* OR "missing data" OR "sensor error") AND (conformal OR "prediction interval"
   OR calibrat* OR abstain* OR reject* OR "selective prediction")`.
3. Follow citations forward and backward from Liu 2026, MuViS-C and Wang 2025.
4. Search Google Patents, Espacenet and PATENTSCOPE from US 10,365,331. A patent attorney is needed
   for any freedom-to-operate view.
5. Dedicated searches for N07, N09 and N18.
