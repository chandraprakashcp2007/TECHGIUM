# Synthetic data specification

**All values are invented.** The generator exists to test code against a known truth. It is not
fitted to any cell, and scores on it say nothing about real batteries.

Version `SYN-v1`, implemented in [simulate.py](../healthhalo/simulate.py).

| Quantity | Model |
|---|---|
| Condition | Charge rate uniform on 0.5-3 C, depth of discharge uniform on 0.3-1, shared random effect |
| Fade rate | `0.05 * (0.4 + 0.3*rate + 0.8*depth) * exp(condition effect + cell effect)` |
| Loss at week w | `fade * (w/20)^0.75 + 0.0004 * max(0, w - knee)^2`, knee uniform on 20-60 weeks |
| Internal capacity | `initial * (1 - loss)`, floored at 5% |
| Resistance | `initial * (1 + 2.5*loss)` |
| Open-circuit voltage | `3.0 + 0.45*(1 - exp(-12*soc)) + 0.75*soc` |
| Terminal voltage | open-circuit voltage minus current times resistance |
| Delivered capacity | Charge delivered before 3.0 V |
| Recorded capacity | Delivered capacity plus Gaussian error, sd 1 mAh |
| Telemetry | V, I, T every 30 s during the reference discharge, with small Gaussian noise |

Default: 6 conditions, 4 cells each, 40 weeks, a reference test every 4 weeks.

**Labelling.** File names start with `SYNTHETIC_`, each row has `data_origin=SYNTHETIC`, and IDs start
with `SYN-`. The schema rejects a mismatch. The truth file is named `truth_NOT_A_MODEL_INPUT`.

**Missing on purpose.** Chemistry-based ageing, relaxation, capacity recovery, hysteresis, calendar
ageing, pack imbalance and sensor faults. Recorded temperature does not affect ageing.

**Reproducibility.** The same seed and locked environment give identical CSV bytes, which is tested.
Identical bytes across operating systems are not promised.
