# How HEALTHHALO compares with earlier work

Based on web search on 2026-12-25. Most papers were read as abstracts or search excerpts. IEEE Xplore,
Scopus and full patent databases were **not** searched. "Not found" never means "does not exist". No
feature is claimed as a world first, patentable or industry-leading.

| Feature | Existing prior art | HEALTHHALO implementation | Evidence | Novelty status |
|---|---|---|---|---|
| Withholding SOH when inputs are bad | [Volvo US 10,365,331](https://patents.google.com/patent/US10365331B2/en) computes SOH only after signals pass criteria | DecisionShield: interval width plus 12 sensor checks | [E04](results/step2.md) | Established |
| Confidence attached to SOH | [US 8,269,502](https://patents.google.com/patent/US8269502B2/en); [Eatron US 12,092,699](https://patents.google.com/patent/US12092699B1/en) | Evidence grade A–D | Grade did not track accuracy | Established |
| Conformal SOH intervals | [Liu 2026](https://arxiv.org/abs/2610.41696); [conformal SOH and RUL](https://www.researchgate.net/publication/383565155) | Conformal over cells, [weighted by cell like others](https://doi.org/10.1016/j.rineng.2026.114014) | E02, E07 | Established |
| Correcting current-sensor error before SOH | [US 10,408,880](https://patents.google.com/patent/US10408880B2/en); [sensor-fault estimation](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10537895/) | Not done. The error is shown as a blind spot | E04 | Established by others |
| SOH with sensor uncertainty and fault detection | [Journal of Energy Storage 2023](https://www.sciencedirect.com/science/article/abs/pii/S2352152X23020649) | Sensor checks beside the estimate | E04 | Established |
| Uncertainty-aware SOH | [BEM-SOH](https://arxiv.org/abs/2612.17076) | Simple interval that widens with distance | E11 | Established |
| Corruption benchmark | [MuViS-C](https://arxiv.org/abs/2609.18396), battery state of charge | Battery-C: volts, amps and seconds; SOH; coverage and abstention | E04, 24 cells | Partially established |
| Measuring silent failure of SOH intervals by fault type | Close: [2026 preprint](https://doi.org/10.2139/ssrn.7372428) for RUL with damaged capacity data | Share answered as normal with the truth outside the interval | E04: 45% at 20% gain error | **Narrow possible gap, not confirmed** |
| Learned abstention for unseen fault types | Selective prediction is a known field | Tested against a width limit | E07: no improvement | Negative result |
| Own-history check | Trend checks are common | Evidence only | E07: 32% of the largest errors | Established idea |
| RUL with abstention | [Wang 2025](https://ideas.repec.org/a/eee/reensy/v262y2025ics0951832025003783.html): RUL intervals with faulty sensors | 60-day limit; always withheld | E08 | Partially established |
| Battery passport | [EU Regulation 2023/1542](https://eur-lex.europa.eu/eli/reg/2023/1542/), Article 77; vendor certificates | Research record with withheld values kept as withheld | Tests | Established. Not an EU passport |
| Assistant that cannot invent numbers | [Proof-Carrying Numbers](https://arxiv.org/abs/2509.06902) | Tools, templates and a number check | E10 and tests | Partially established |
| Tamil battery alerts and voice that also abstain | No match found | Three languages, one gate | Tests; not reviewed by a native speaker | **Possible gap, not confirmed** |
| One system joining all parts | No single source found | This prototype | Working local system | Integration, not a scientific claim |

## Two close papers found in this search

| Paper | What it already shows | What is left |
|---|---|---|
| [Faisal Prodhan and others, 2026](https://doi.org/10.2139/ssrn.7372428), preprint | Under missing and faulty **capacity** data, ordinary RUL intervals keep their label but lose coverage: 0.90 falls to 0.54. Widening them by the observed corruption repairs it. 31 cells | It needs to **see** the damage. We measure faults in volts, amps and seconds that no check sees, such as a wrong current scale, and whether the system abstains |
| [Processes 14(21), 3557, 2026](https://doi.org/10.3390/pr14213557) | Battery SOC and SOH intervals lose coverage on other cells, protocols and chemistries. A few labels from the same cell restore it | The paper says that sensor faults were not evaluated |

The first was read as an abstract, the second in parts of the full text. **Together they answer part of our original question.** "Intervals can fail
silently" is no longer new. What we did not find is a measurement by sensor-fault type for SOH that
also includes abstention. That is a gap in our search, not proof of a first.

## Summary matrix

The [literature table](research/README.md) lists 183 further publications by area.

| Research area | Existing solutions | HEALTHHALO contribution | Evidence |
|---|---|---|---|
| SOH estimation | Capacity-curve features, machine learning, large networks | None in accuracy. A small, checked baseline | 3.98 points, 24 cells |
| RUL | Early-life prediction, sequence models | Refuses to show a number with a weak interval | E08: always withheld |
| Physics-informed learning | Models with physical constraints | Tested a learned residual: no gain | E07 |
| Uncertainty and conformal intervals | Established, including for SOH and RUL | Applied over whole cells, not single rows | E02, E13 |
| Distribution shift | Coverage loss shown by others | Three outside cells, all withheld. One reference test helped on two | E09, E12, E15 |
| Sensor faults | Detection and correction are established | Share of silent errors by fault type and size | E04, E13, simulated |
| Selective prediction | An established field | A learned score did not beat a width limit | E07 |
| Consistency checks | Trend and plausibility checks are common | A coherence audit noticed 1.4% of silent errors | E14, negative |
| Digital twin | Data-linked battery models | An illustration tied to recorded data. Not a simulation model | Browser test |
| Passport | EU regulation, vendor certificates | Withheld values stay withheld in the record | Tests |
| Explaining faults | Many diagnosis methods | Lists other causes and what to inspect; claims no certainty | Tests |

## Honest position

The parts are known. What may be new is the **measurement**: how often battery-health systems that
report an interval, and may abstain, are silently wrong, by type and size of sensor fault. That needs
a library search, more cells and real sensor data before anyone claims it.

## Next checks

1. Library search on the terms in [research-plan.md](research-plan.md).
2. Read in full the 2023 sensor-uncertainty paper, BEM-SOH and Wang 2025.
3. Patent review by a qualified professional before any product use.
