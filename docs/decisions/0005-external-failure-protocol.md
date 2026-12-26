# 0005: Why the models fail on outside cells, and what might help

Written 2026-12-26, after looking at the outside cells and **before** fitting anything below. The three
outside cells were already used in E09 and E12, and their curves were inspected first. So E15 is
**exploratory**: it can explain a failure and suggest a method. It cannot validate one.

## Seen before writing this

- Units and current signs are right. Capacity matches the Zhu files' own column within 0.2 mAh.
- The share of capacity delivered between 4.0 and 3.6 V is about 0.53 in training, 0.37 and 0.42 in the
  Zhu cells. Inside one Zhu cell it hardly changes.
- The CALCE voltage is about 0.17 V lower before July 2010 than after, at the same capacity.

## E15 methods

| Group | Method | Labels used from the target cell |
|---|---|---|
| Frozen | mean, window ratio (physics), linear, hybrid, forest, boosting | none |
| Unlabelled alignment | CORAL: match mean and covariance of the first 10 target inputs to training | none |
| Other outside cells | window ratio and linear fitted on ISU plus the other outside cells, equal weight per cell; and on the other Zhu cell alone | none |
| One reference test | last measured capacity kept constant (**the baseline to beat**); window ratio rescaled; linear rescaled; linear shifted | first 1 or 3 tests |

- Splits are by cell and condition. The reference tests of a cell are never scored.
- The one-reference methods are also tested on held-out ISU cells, where 24 cells give a real test.
- **Interval for one-reference methods:** the same procedure is applied to each calibration cell, and the
  90% group-conformal quantile of its errors is used. It is not tuned on the outside cells.
- **Withholding rule, fixed now:** withhold if the half-width is over 0.15, or if the estimate is above
  the last reference by more than the half-width, because capacity does not normally rise.
- **Reported:** MAE, RMSE, bias, coverage, half-width, share withheld, error among answered (selective
  risk), and false confidence (answered with the truth outside the interval), per cell.

## Also measured

- Random-row split against cell split, to show the size of leakage if it were done wrong.
- C/5 label against C/2 capacity in the raw ISU files, for label consistency.
- The CALCE cell before and after its voltage jump, each with its own reference.

## When a method may enter the product

Only if it beats "last measured capacity" on held-out ISU cells with a bootstrap interval that excludes
zero, **and** its intervals hold on the outside cells. Even then the battery rule stays: outside
batteries remain withheld until an independent dataset confirms it.

## Added after the first run, before the second

The first run found that a reference test helps the Zhu cells and not CALCE. Two things changed:

- **Correction:** the jump finder picked a small step in March 2010. It now takes the split that best
  separates the voltage levels into two parts, which was the intended meaning.
- **New question: can a cell's own voltage level reveal a voltage offset?** For each test, take the
  mean voltage while 5% to 15% of rated capacity is delivered. Compare it with the cell's previous
  test. The limit is the 99th percentile of clean changes in training cells (each cell counts equally).
  It is then tested on held-out ISU cells, clean and with the simulated voltage bias (F04V), current
  bias (F04I) and current gain (F05I) starting at that test, and on the outside cells. **CALCE inspired
  this check, so its result there is an illustration, not a test.**
- The unadapted linear model is also scored on exactly the tests used for the reference methods.
- **Does interval width predict a miss?** A 2026 preprint (arXiv 2611.06158) reports that it does not.
  Checked on the stored E04 cases as AUROC of the half-width, for misses and for errors above 0.10. This
  was looked at once before it was added here.
