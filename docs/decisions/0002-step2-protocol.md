# 0002: Step 2 pilot protocol, frozen before the corruption experiments

- **Date:** 2026-12-25. Written after the clean baselines (E02) ran and **before** any corrupted
  record was scored. The repository has no commits yet, so this order is stated, not provable.
- **Status:** Pilot. 24 cells support a comparison of policies, not a guarantee.

## Fixed choices

| Choice | Value | Reason |
|---|---|---|
| Data | 24 ISU-ILCC cells, one random cell from each of 24 random conditions, seed 20261225 | Most independent units per megabyte |
| Input | V, I and time from the C/2 discharge, 4.0 V to 3.6 V, as charge in three equal voltage bands | About half the discharge |
| Label | C/5 capacity from a separate discharge in the same reference test, over rated capacity | Does not share a trace with the input |
| Folds | 6 rotating folds by condition: 10 cells train, 10 calibrate, 4 test. Each cell is tested once | No tuning, so no validation set |
| Intervals | Split conformal, nominal 90%, equal weight per cell | Average coverage for exchangeable clean cells only |
| Primary model | `linear` | Transparent, and its interval widens away from training data |
| Comparison | `random_forest`, `window_ratio`, `mean` | Forest was more accurate on clean data, so it is reported beside the primary |
| Large error | more than 0.10 SOH | Clean error rules out a 0.05 tolerance here. **0.10 is a research tolerance, not one a user should accept** |
| Interval miss | truth outside the interval | |
| Width limit | half-width above 0.15 SOH abstains | About 1.2 times the typical clean width |
| Quality limits | warn above 1.5 times the largest value on clean training cells; abstain above 3 times that limit; any missing value warns, 20% abstains | Engineering choice, to be judged by E04 |

Known bias: the voltage window was chosen from four candidates after seeing their correlation with
SOH on all 24 cells, and the tolerance and width limit after seeing clean test error. Clean accuracy
is therefore slightly optimistic.

## Policies compared

| Policy | Rule |
|---|---|
| `never` | Answer whenever the window is covered |
| `width` | Abstain when the interval is too wide |
| `quality` | Sensor-quality checks only |
| `both` | Width and quality. Dashboard default |
| `both_ref` | As `both`, plus comparison with the programmed test current |

`both_ref` needs a known commanded current. A laboratory or charger has one; a driving vehicle does
not. It is reported separately so its benefit is not mistaken for a general one.

## Measures

- **Silent miss:** decision NORMAL and truth outside the interval. **Silent large error:** decision
  NORMAL and error above 0.10. Both are shares of all cases and always appear with the answer rate.
- **Harmful case:** corruption moved the prediction by more than 0.05 SOH, or prevented one.
- Detection rate, false-alarm rate on clean records, and latency from fault onset to detection.
- Precision is computed for an equal mix of clean and corrupted records, which is not a field rate.
- Intervals are 95% bootstrap over the 24 cells. Three corruption seeds measure repeatability.

## Hypotheses tested here

H1, H2, H3 and H4 of the [research plan](../research-plan.md), as a pilot. H5 needs UConn-ILCC and
is not tested. No correction for multiple comparisons is applied, so results are exploratory.
