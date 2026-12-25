# Battery-C: proposed corruption taxonomy

**Pilot version 0.1 is in [batteryc.py](../healthhalo/batteryc.py).** Its levels are listed there; only
F04 voltage level 1 and F05 current levels 1-2 have a source. Results are in
[results/step2.md](results/step2.md). Battery-C injects simulated faults into recorded
telemetry. Results describe simulated faults and are not evidence about real sensor failures.

## Rules

- Corrupt inputs only. Labels and raw files never change.
- Express every parameter in physical units, not standard deviations.
- Record family, severity, channel, time range, seed and version for every corrupted record.
- Always run the clean control. Severity 0 must return the input unchanged.
- One fault at a time in the main protocol. Combined faults form a separate protocol.
- Freeze a released version with checksums and never edit it.

## Families

"Expected visibility" is a hypothesis to test (H2), not a finding.

| ID | Family | Channels | Parameter | Expected visibility |
|---|---|---|---|---|
| F01 | Random dropout | V, I, T | fraction of samples missing | Loud |
| F02 | Burst dropout | V, I, T | gap length (s) and position | Loud |
| F03 | Stuck value | V, I, T | duration (s) | Loud on V, quieter on constant I |
| F04 | Constant bias | V, I, T | offset (mV, fraction of 1C, C) | **Silent** |
| F05 | Gain error | V, I | percent | **Silent** |
| F06 | Linear drift | V, I, T | offset per hour or per week | **Silent** if slow |
| F07 | Nonlinear drift | V, I, T | final offset and shape | Silent if slow |
| F08 | Gaussian noise | V, I, T | sd (mV, fraction of 1C, C) | Loud |
| F09 | Spikes | V, I, T | rate and height | Loud |
| F10 | Resolution loss | V, I, T | step size (mV, fraction of 1C, C) | Medium |
| F11 | Clipping | V, I | limit (V, C-rate) | Medium |
| F12 | Channel delay | one channel against another | lag (s) | Quiet at constant current |
| F13 | Downsampling | all | interval (s) | Loud if timestamps are kept |
| F14 | Timestamp errors | time | fraction of stamps repeated or reversed | Loud |
| F15 | Sudden offset | V, I | step (mV, fraction of 1C) at a random time | Loud |

F14 and F15 were added in step 2. The pilot has no temperature faults, because the data has none.

Later candidates: clock drift, unit mix-ups, swapped channels and spliced histories. The last three
belong to the tamper study, because they are not sensor faults.

## Severity anchors

Five levels are planned. **Level 1 is a healthy sensor at its documented limit**, which gives the
benchmark its sharpest question: does the system fail even when the sensor is within specification?
Levels 2-5 need evidence about degraded sensors, and none has been found yet.

| Quantity | Anchor | Source | Status |
|---|---|---|---|
| Cell voltage error | 1.5 mV headline ADC accuracy | [TI BQ79616-Q1](https://www.ti.com/lit/gpn/bq79616-q1), SLUSE81F, page 1 | Sourced, level 1 |
| Cell voltage error, other part | 5 mV at 25 C, 10 mV over 0-60 C, 15 mV over -40 to 85 C | [TI SSZT315](https://ti.com/lit/SSZT315), BQ769x2 | Snippet, confirm |
| Voltage step size | 0.19073 mV per count | TI BQ79616-Q1, electrical characteristics | Sourced |
| Current total error | 1% typical, 3% maximum, -40 to 125 C | [TI TMCS1108-Q1](https://ti.com/lit/gpn/TMCS1108-Q1), page 1 | Sourced, level 1 |
| Current offset | 40 mA, drifting 0.2 mA per C | TI TMCS1108-Q1, page 1 | Sourced, see scaling |
| Reporting interval | at most 30 s | GB/T 32960.3-2016 | Snippet; 2025 edition not read |
| Dropout rates, gap lengths | none | TODO-SOURCE | Missing |
| Temperature sensor error | none | TODO-SOURCE | Missing |
| Drift rates, spike rates, delays | none | TODO-SOURCE | Missing |
| Degraded-sensor levels 2-5 | none | TODO-SOURCE | Missing |

A level without a source may be used in code tests. It may not be described as realistic.

### Scaling to small cells

A vehicle current sensor cannot be copied onto a laboratory cell. ISU-ILCC cells are 250 mAh, so the
C/5 reference discharge is 50 mA, and a 40 mA offset would be an 80% error. Current offset, noise and
step size are therefore defined as a **fraction of the 1C current**. Choosing that fraction needs a
vehicle pack's capacity and its sensor's range, which is still to be sourced. Gain error is already
relative and needs no scaling.

## Limits from the datasets

- ISU-ILCC lists no temperature channel, so temperature faults cannot be studied there.
- Its sampling interval was not documented. The files show 5 s, so delays under 5 s cannot be studied.
- Which signal is corrupted matters. The reference test that supplies the label must stay clean, so
  the model must take its input from a separate recording, or a corrupted copy of the same one.
  If it is the same recording, clean accuracy is trivially high because the capacity is in the input.
  The pilot uses the C/2 discharge as input and the separate C/5 discharge as label.

## Acceptance tests

Severity 0 is an identity; the same seed gives the same bytes; labels and raw files keep their
hashes; each fault matches its formula on a hand-made signal; nominal severity order is preserved;
missing channels raise an error instead of being skipped.
