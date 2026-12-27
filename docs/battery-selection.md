# Battery selection

Decided 2026-12-25. For the project team and evaluators.

> **This choice is provisional.** It rests on EV practice, open data and safety. See
> [what TECHgium asks for](#what-techgium-asks-for).

## What TECHgium asks for

**TG0902122 is not a challenge statement. It is this project's own entry number.** The public list
"Teams Shortlisted from Presentation Round", linked from the
[TECHgium portal](https://ltts.techgium.com/) (10th edition), shows it beside the title *Healthhalo -
Uncertainty-aware battery state of health monitering* [sic]. Read on 2026-12-26.

| Question | Answer from public pages |
|---|---|
| Does it require EV traction use? | No public requirement found |
| Chemistry, module or cell, voltage, capacity? | No public requirement found |
| Is a single 18650 cell acceptable? | Nothing found against it. **Not confirmed** |
| What form may a prototype take? | The portal's FAQ allows software, simulation, hardware or a vehicle |
| What is judged? | Innovation, social impact, technical knowledge, completeness of the prototype |

Challenge texts and rules for the next round are behind the portal's login. The team should check them for
a battery requirement, and for rules about ownership and publication.

## Decision

**One protected NMC/graphite 18650 cell of 2.0 Ah, configuration 1S1P**, for a later supervised test in
a battery laboratory. The reference cell is the Samsung INR18650-20R.

Nothing was bought, and no cell was tested. HEALTHHALO **withholds every estimate** for this battery
until it has its own accuracy test. The only battery with validated estimates is the 0.25 Ah NMC
laboratory cell in the dataset.

## Why this cell

| Reason | Evidence |
|---|---|
| Same chemistry family as our models | ISU-ILCC cells are NMC/graphite |
| Its discharge crosses our 4.0–3.6 V input window | 4.2 V full, 2.5 V empty |
| Independent open data on the same cell | [CALCE](https://calce.umd.edu/battery-data) lists INR 18650-20R as LiNiMnCo/graphite, 2000 mAh |
| Used in Indian electric two-wheelers | NMC and LFP packs are both sold. No reliable market share was found |
| Low current for the test | C/2 is 1 A, far below the cell's limit |

## Alternatives

| Option | For | Against | Decision |
|---|---|---|---|
| **NMC 18650, single** | Matches models, data and format | Less heat-tolerant than LFP; needs strict protection | **Chosen** |
| LFP cell | Good safety and cycle life, common in EVs | Its voltage stays near 3.2–3.3 V, so our input window does not exist. Needs a new method and new data | Later study |
| NMC module or pack | Closer to a vehicle | Higher energy and risk; imbalance hides single-cell ageing; no suitable open data within our limit | Later, with an industrial partner |
| Solar storage battery | Easy to obtain | Slow, shallow cycling. Does not represent traction use | Rejected |
| LCO cell | Open CALCE data | Phone and laptop chemistry. Our models fail on it ([E12](model-evaluation.md)) | Rejected |

A single cell represents the **chemistry and format**, not a pack. It says nothing about cell
imbalance, contactors or pack wiring.

## Limits

From the [INR18650-20R specification](https://www.akkuman.de/shop/mediafiles/PDF/Samsung/27363/edac106746a47cd69517d9bcfbe1fe76bec8d67f_139543_en.pdf)
(variant 20R4, version 1.0). Check the sheet of the exact cell you buy.

| Quantity | Maker's value | Planned test |
|---|---|---|
| Capacity | At least 2,000 mAh at 0.4 A to 2.5 V | Measured at C/5, 0.4 A |
| Nominal voltage | 3.6 V | |
| Charge | 4.20 V, 1 A standard, stop at 100 mA | The same standard charge |
| Continuous discharge | 20 A without temperature cut-off | **1 A (C/2)**, matching the model's input |
| Discharge cut-off | 2.5 V | 2.75 V, for margin |
| Ambient, charging | 0 to 45 °C | 23 ± 3 °C |
| Ambient, discharging | −20 to 60 °C | 23 ± 3 °C; stop at 45 °C cell surface (project choice) |

## Test architecture

```mermaid
flowchart LR
  CELL[Protected cell in insulated holder] --> FUSE[Fuse at the positive terminal]
  FUSE --> BMS[Certified protection circuit]
  BMS --> CYC[Laboratory battery tester]
  T[Tester's temperature probe] --- CYC
  CYC -->|recorded file| PC[HEALTHHALO, offline]
  ARD[Arduino resistor bench] -.->|separate bench, no cell| PC
```

- The battery tester does all charging, discharging and measuring. It has its own voltage, current,
  temperature and time limits.
- **The Arduino, Raspberry Pi and breadboard never touch the cell.** They stay on the
  [resistor bench](hardware.md).
- HEALTHHALO only reads the finished recording. It cannot control the cell or override protection.
- Protection must cover over-charge, over-discharge, over-current, short circuit and temperature. EV
  packs in India fall under AIS-156, whose
  [Amendment 3](https://www.acma.in/uploads/ciculer-attachement/Amendment%203%20to%20AIS%20156.pdf)
  adds battery-management requirements. A bench cell is not certified by following them.

## Test plan

The full [test protocol](battery-test-protocol.md) has equipment, safety, uncertainty and a record form. In
short:

1. A battery laboratory reviews this plan, provides the tester, fire protection and supervision, and
   signs it off. **Stop here without that.**
2. Inspect the cell: maker, date code, no dents, 3.0–4.2 V at rest. Record its serial label.
3. Standard charge, rest 1 hour, discharge at C/5 to the cut-off. This is the true capacity.
4. Standard charge, rest 1 hour, discharge at C/2. This is the model's input.
5. Repeat steps 3 and 4 three times, on at least five cells of different age.
6. Write a loader for the tester's file. Compare withheld and answered results with the measured
   capacity. Report error, interval coverage and share withheld.
7. Only then consider changing this battery's status in
   [batteries.yaml](../config/batteries.yaml).

Expect a poor first result: the models were trained on cells eight times smaller, and models did not
transfer to any outside cell so far. One reference test per cell helped on two of three outside cells
([E15](model-evaluation.md#e15-why-the-models-fail-outside)), so the protocol includes one.

Never puncture, short, overcharge, over-discharge or heat a cell on purpose.

## In the software

[batteries.yaml](../config/batteries.yaml) holds each battery's chemistry, size, configuration, status
and source. Battery health shows the table. An estimate for another chemistry or size is refused with
the reason. Every result states whether it is recorded, simulated, synthetic or from hardware.
