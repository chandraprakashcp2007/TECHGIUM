# Battery test protocol

> **PLANNED — NOT CARRIED OUT.** No cell was bought or tested. For the battery laboratory that would run
> it. The laboratory's own rules come first.

Cell and reasons: [battery selection](battery-selection.md). Question: does a HEALTHHALO estimate for this
cell agree with its measured capacity, before and after one reference test?

## Is the cell suitable?

| Question | Finding |
|---|---|
| Chemistry | NMC/graphite, like the training cells. The exact cathode mix may differ |
| Voltage | Crosses the 4.0–3.6 V input window |
| Size and shape | 2.0 Ah cylinder; the models saw 0.25 Ah pouches. **Not matched** |
| Discharge rate | C/2 is possible, so the input can match |
| Expected accuracy without a reference test | **Poor.** Two other 18650 cells gave errors of 37 and 10 points ([E15](model-evaluation.md#e15-why-the-models-fail-outside)) |

## Equipment

| Item | Minimum |
|---|---|
| Battery tester | 0–5 V, 2 A or more, with its own voltage, current, time and temperature limits |
| Cell holder | **Four wires**: separate contacts for current and for voltage |
| Temperature probe on the cell | ±1 °C, connected to the tester's stop limit |
| Temperature chamber or controlled room | 23 ± 3 °C, logged |
| Fuse and certified protection circuit | Rated by the laboratory for this cell |
| Fire protection | Fire-resistant enclosure, smoke detection, the laboratory's own extinguishing plan |
| Reference resistor or calibrated meter | Valid calibration certificate for current and voltage |

The Arduino, Raspberry Pi and INA219 are **not** part of this test.

## Why four wires

The estimate depends strongly on voltage. We added constant errors to 532 real recordings:

| Error added | Change in estimate, median | 95th percentile |
|---|---|---|
| 5 mV | 0.4 points | 1.0 |
| 10 mV | 0.7 | 1.9 |
| 20 mV | 1.2 | 3.1 |
| 50 mV | 4.3 | 8.3 |
| 1% of current | 0.8 | 0.9 |

At 1 A, a contact of only 50 mΩ adds 50 mV when the voltage is read through the current wires. A CALCE
cell shows a step of 0.17 V between two test dates, and no check of ours explains it.

## Safety

1. A trained person supervises. Nobody works alone. The laboratory approves this plan in writing.
2. Wear eye protection. Keep metal tools and jewellery away from the cell.
3. Refuse a cell with a dent, leak, torn sleeve, smell, or a resting voltage outside 3.0–4.2 V.
4. Check polarity with a meter before inserting the cell. Test the tester's limits with a resistor first.
5. **Stop at once** at 45 °C on the cell, 4.25 V, below 2.5 V, a temperature rise above 1 °C a minute,
   smell, swelling or noise. Then follow the laboratory's emergency plan and do not touch the cell.
6. Store at about half charge. Dispose of cells through the laboratory's battery waste route.

Never short, puncture, overcharge, over-discharge or heat a cell on purpose. The stop values are project
proposals. The laboratory and the cell maker's sheet decide.

## Steps

| # | Step | Setting |
|---|---|---|
| 1 | Check the tester | Current and voltage against the reference at 3 points; record |
| 2 | Inspect and label the cell | Maker, date code, mass, resting voltage |
| 3 | Standard charge | 1 A to 4.20 V, hold until 100 mA |
| 4 | Rest | 1 hour |
| 5 | **True capacity** | 0.4 A (C/5) to 2.75 V |
| 6 | Charge and rest again | As steps 3 and 4 |
| 7 | **Model input** | 1 A (C/2) to 2.75 V, a sample at least every 5 s |
| 8 | Repeat steps 3–7 | Three times. The spread is the repeatability |
| 9 | Other cells | At least five, of different age. Never mix cells between fitting and testing |
| 10 | Repeat step 1 | A change since the start is tester drift |

The first full set for a cell is its **reference test**. Later sets are for scoring only.

## Calculating

- Capacity: `Q = Σ I × Δt / 3600`, in Ah. SOH: `Q at C/5 ÷ 2.0 Ah`. State the rated value used.
- Standard uncertainty of capacity: `u(Q)/Q = √(u(I)² + u(rep)² + u(T)²)`, each relative to its value.
  - `u(I)`: from the tester's calibration certificate. A limit of ±a gives `a/√3`.
  - `u(rep)`: standard deviation of the three repeats, divided by √3.
  - `u(T)`: from the chamber's range and the change you measure between two temperatures.
- Example, with assumed values: ±5 mA on 0.4 A gives 0.72%; repeats 0.3%; temperature 0.3%. Together
  0.84%, so ±1.7% with k = 2.
- Report the estimate's error with this uncertainty beside it. Smaller differences mean nothing.

## Record

Use [battery-test-record.csv](examples/battery-test-record.csv), one row per step, and keep the tester's
raw file unchanged with its SHA-256. The one row in the file is an example, not a result.

## Decide before looking at results

| Result on later tests | Action |
|---|---|
| Error with a reference test is not below "last measured capacity" | Keep withholding |
| Fewer than 90% of truths inside the interval | Keep withholding |
| Both pass on at least five cells | Propose a change of the battery's status, with this record |
