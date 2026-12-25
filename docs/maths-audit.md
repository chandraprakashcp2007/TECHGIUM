# Maths audit

Evidence: run `S00-20261225T132215Z-5da40a`, made by
[audit.py](../experiments/S00_math_audit/audit.py). It is idealised simulation without battery data.
The run predates the first commit, so its manifest records no commit hash. Regenerate with
`uv run python experiments/S00_math_audit/audit.py --out <new folder>`.

## Variance budget: B = 1/k is not universal

Let `M_t` be the forecast of a fixed end-of-life time and `s_t^2` its true conditional variance. Then
`E[(M_{t+1} - M_t)^2 | F_t] = s_t^2 - E[s_{t+1}^2 | F_t]`. This follows from the law of total variance
and needs one fixed target, nested information and true conditional moments. A model's own "plus or
minus" need not satisfy any of these.

Pooled B is total squared revision divided by total claimed variance reduction.

| Case | Pooled B | 90% interval coverage | Lesson |
|---|---|---|---|
| Ideal forecaster | 1.00 | 90% | Works as intended |
| Constant bias of 10 | 1.00 | 0% | Wrong but passes |
| Variance reduced by a constant | 1.00 | 59% | Overconfident but passes |
| Variance multiplied by 0.25 | 3.99 | 59% | B = 1/k holds for pure scaling only |
| Lagging forecaster | 0.18 | not computed | Detected; revisions correlate at 0.97 |
| EOL redefined midway | 1.64 | not computed | Definition change looks like model failure |
| Every second forecast missing | 1.00 | not computed | Harmless when gaps are unrelated to health |

- **Do not average per-step ratios.** With an ideal forecaster whose variance is random, 13% of
  denominators were negative. The ratio of means was 1.00. The mean of ratios was -1.5 here and 4.5
  in an earlier exploratory run, so it is not a usable statistic.
- **Few batteries say little.** The central 95% range of B for an ideal forecaster is 0.02-4.6 with
  one path, 0.64-1.49 with 40 and 0.76-1.26 with 100.
- **Auditing only surviving batteries creates false alarms.** A perfect forecaster of a constant-hazard
  life shows a revision of +1.0 per cycle among survivors, and about 0 when failures are included.
- **Correlated cells break naive tests.** With correlation 0.3 among 40 cells, a nominal 5% test
  rejected 64% of the time.

**Decision.** The audit is a supporting diagnostic. It never widens an interval and never certifies
accuracy.

## Label noise: 0.798 sigma is not a general MAE floor

`E|e| = sigma * sqrt(2/pi)`, about 0.798 sigma, holds for zero-mean Gaussian error. Other shapes with
the same sigma give 0.707 (Laplace), 0.637 (Student t, 3 degrees of freedom) and 0.866 (uniform).

It bounds expected MAE from below only when the prediction is also independent of the label error.
That fails if features and label come from the same discharge. Error in a cell's reference capacity
is shared by all its labels and does not average out. A finite test set can also score below the
floor by chance.

**Decision.** No floor is reported until repeat measurements identify sigma and the assumptions are
checked.

## Interval coverage and risk

These are exact results, assuming exchangeable units.

| Calibration units | 5th-95th percentile of realised coverage, nominal 90% |
|---|---|
| 9 | 72%-99% |
| 16 | 83%-100% |
| 20 | 78%-98% |
| 40 | 82%-97% |
| 100 | 85%-94% |

The 16-unit row is not better than 20: rounding makes its intervals wider, with mean coverage 94%.

Producing intervals does not make a model calibrated. The guarantee is an average over units, not a
promise about one battery, and it does not survive corruption or shift. That gap is what the
flagship measures.
