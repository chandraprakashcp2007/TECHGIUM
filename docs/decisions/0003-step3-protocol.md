# 0003: Protocol for the gate redesign, RUL and external test

- **Date:** 2026-12-25, written before any of these experiments ran and before the external data was
  downloaded. There is still no commit, so the order is stated, not provable.
- **Status:** Exploratory. The 24 ISU cells were already used in step 2, so E07 is development
  evidence on reused cells. Only E09 uses unseen cells.

Folds, input window, labels, tolerances (large error 0.10) and Battery-C 0.1 stay as in
[0002](0002-step2-protocol.md). Bootstrap intervals are over cells.

> Later note: E10 and E11 were added after this protocol. See [results](../results/step3.md).

## E07: models and gate

**Models on clean data.** Adds `hybrid` (window ratio plus a ridge model of its residual) and
`boosting` (small gradient boosting) to the step 2 models. The gate's model changes only if a
candidate lowers mean error with a paired 95% interval excluding 0 **and** its interval still widens
away from training data.

**Learned risk gate.** A logistic regression predicts "error above 0.10" from the size of each sensor
check relative to its limit, and the interval width. It trains on corrupted copies of the
**calibration** cells. For each test family, that family and its V/I sibling are left out of
training, so the result is for a fault type the gate has never seen.

Primary comparison: silent large errors at the normal-answer rate of the step 2 `both` policy, for
`risk` against `width`. It counts as an improvement only if the paired interval excludes 0.

**History check.** The current record's estimate is compared with a straight line through the
cell's previous three estimates. The limit is the 99th percentile on clean training cells. The fault
starts at the current record; earlier records are clean. This can expose a *new* current fault
without a reference, but not one that was always there. Reported: recall for F04 and F05, and false
alarms.

## E08: remaining useful life

- **Definition:** days of continued laboratory cycling until measured SOH first crosses 0.80 of
  rated capacity, by linear interpolation. Cells that never cross are censored, excluded and counted.
- **Input:** estimated SOH history up to the current test, at least three tests. Never the label.
- **Methods:** `mean_life` (average training lifetime minus age), `trend` (line through the last five
  estimates), `ridge` (SOH, slope, age).
- **Gate:** no RUL if the SOH estimate is rejected, history is too short, SOH is already below 0.80,
  or the 90% interval half-width exceeds 60 days.
- RUL is meaningful only for the same constant cycling. It is not a vehicle life estimate.

## E09: external cells

- **Data:** Zhu et al., Zenodo 6379166, CC BY 4.0, NCM 18650 cells from another laboratory, cycled at
  1C discharge. One random cell at 25 C and one at 45 C with a compressed file under 6 MB, seed
  20261225. This keeps total dataset downloads below 100 MB.
- **Test:** the frozen step 2 models, no refitting. Label: discharge capacity of the same cycle over
  rated capacity. This label shares its discharge with the input, unlike ISU-ILCC.
- **Expectation:** discharge rate, cell size and chemistry differ, so estimates should be poor and
  the system **should abstain**. Reported: share answered as normal, error, coverage, and which
  checks fire, with and without a scope check on discharge rate.
- Two cells are a case study. No accuracy or generalisation claim can follow from them.
