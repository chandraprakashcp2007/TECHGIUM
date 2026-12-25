# 0004: Protocol for the CALCE cell and the detection metrics

Written 2026-12-25, before the CALCE file was opened.

## E12: CALCE CS2_8

- **Why this cell:** it is discharged at C/2, like the training data, and it is the largest CS2 file
  that fits the 100 MB dataset limit (93.8 MB was used, this file is 4.35 MB).
- **Difference from training:** LCO instead of NMC, prismatic, 1.1 Ah, other laboratory, other tester.
- **Models:** the frozen step 2 models, all six folds. Nothing is refitted.
- **Label:** capacity of the same discharge, integrated from current, divided by 1.1 Ah.
- **Included:** every full discharge that starts above and ends below the input window. Exclusions are
  counted by reason.
- **Reported:** MAE, RMSE, bias, coverage, interval width, share withheld, risk among answered.
- **Expected:** no transfer. The chemistry rule must withhold every result, whatever the error is.

## E13: detection and calibration metrics

From the stored E04 cases and the E02 data. No refitting and no new thresholds.

- **Faults:** precision, recall and false-alarm rate of "any check fires", and of ABSTAIN, by fault
  family and severity. Clean records are the negatives. Precision depends on the share of faulty
  records, so it is given at equal shares.
- **Harmful faults:** the same, where harmful means that the interval no longer holds the truth.
- **Unfamiliar data:** AUROC of the interval half-width, home cells against each external cell.
- **Calibration:** coverage at 50, 60, 70, 80, 90 and 95% nominal, held-out cells.
- **Answered results:** MAE, RMSE and share outside the interval among results that were not withheld.

## E14: Prediction Coherence Audit

- **Rules**, applied to a cell's accepted estimates in time order: (a) a rise larger than the two
  intervals allow, meaning the intervals do not overlap; (b) a drop with no overlap; (c) dates out of
  order or repeated.
- **Test:** clean histories give the false-alarm rate. Faults are then added to one test at a time,
  and the share noticed is reported next to the share the sensor checks already caught.
- It is an audit of consistency. It cannot show that a consistent history is correct.
