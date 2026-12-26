# Literature table

[literature.csv](literature.csv) lists 183 publications in 14 areas. It was made on 2026-12-25 from the
open OpenAlex index: 709 records were collected and off-topic ones removed, then up to 13 per area
kept in the index's relevance order.

## Checked on 2026-12-26

Every row was looked up at the DOI's own registry (Crossref or DataCite).

| Check | Result |
|---|---|
| DOI exists and its title matches | 183 of 183 |
| First author, number of authors and venue | Taken from the registry record |
| Year | 28 rows differ by online or issue date. `year` keeps the index's value; `registry_years` lists the registry's |
| Published corrections | 1, noted in the table |
| Retraction notices in the records | None |

**How much was read.** This is a map of the field, not a systematic review.

| Depth | Count |
|---|---|
| Parts of the full text | 3 |
| Abstract | 55, all in the six areas closest to our question |
| Title and catalogue data only | 125, marked `title` |

A row marked `title` supports only "this work exists". Do not cite its findings. Many publishers do not share
abstracts openly, and full texts behind a paywall were not read.

## What agrees and disagrees with us

`relation` and `note` in the table mark 13 works. The ones that count **against** our assumptions:

| Finding by others | What it means here |
|---|---|
| [Interval width does not reveal misses](https://arxiv.org/abs/2611.06158) | Our own data shows the same ([E15](../model-evaluation.md#e15-why-the-models-fail-outside)). The width limit is a weaker safeguard than we assumed |
| Six papers detect or estimate current-sensor errors with a battery model, for example [this one](https://doi.org/10.3390/s23187737) | Our blind spot is a limit of our checks, not of the field |
| [Under 3% error on most samples without target labels](https://doi.org/10.1038/s41467-023-38458-w), 65 cells | Transfer can work with more data and another method. Our simple alignment failed |

In support: coverage breaks on other batteries and
[a few labels from the same battery repair it](https://doi.org/10.3390/pr14213557), and
[average coverage hides cells that are almost never covered](https://doi.org/10.2139/ssrn.7674339).

## Searching the abstracts for our question

531 of the 709 records include an abstract. A keyword search found:

| Records | Count |
|---|---|
| About batteries | 574 |
| Also about health or remaining life | 330 |
| Also mention sensor faults, noise, missing or corrupted data | 20 |
| Also mention uncertainty or intervals | 40 |
| Mention both | 4 |
| Battery work that mentions abstaining or withholding | 1, and it is unrelated |

Keyword searches miss papers that use other words. One of the four is close to this project; see the
[comparison](../research-comparison.md#two-close-papers-found-in-this-search).
