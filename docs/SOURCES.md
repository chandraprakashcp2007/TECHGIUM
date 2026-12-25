# Sources

## Datasets

[data/registry/datasets.yaml](../data/registry/datasets.yaml) is the full record, with a source for
every known field. Checked 2026-12-25. **Downloaded:
24 of 251 ISU-ILCC cells, two Zhu cells and one CALCE cell: 98.15 MB, under the 100 MB limit.**

| | ISU-ILCC (proposed primary) | UConn-ILCC (proposed external test) |
|---|---|---|
| Source | [figshare](https://figshare.com/articles/dataset/_b_ISU-ILCC_Battery_Aging_Dataset_b_/22582234) | [UConn Digital Commons](https://digitalcommons.lib.uconn.edu/reil_datasets/2/) |
| DOI | 10.25380/iastate.22582234.v2 | UNKNOWN |
| Licence | CC BY 4.0 | CC BY 4.0 |
| Chemistry | NMC / graphite | NMC / graphite |
| Cell | 250 mAh pouch-type polymer, 502030 | Panasonic UR18650AA |
| Cells | 251 in 63 conditions | 44 in 11 conditions |
| Channels | Q, V, I, E, time. No temperature listed | UNKNOWN |
| Sampling | 5 s in the reference tests, measured in our subset | 1 Hz |
| Temperature | 30 C incubator | About 22 C ambient |
| Capacity label | C/5 reference test, weekly | Reference test about every 3.5 days |
| End of life | 80% of rated (200 mAh) | Cycled to 65% remaining |
| Access | Open | Open in a browser; automated README request blocked |
| Size | 11.2 GB | 7.6 GB |
| Read | README, cell list, companion-paper excerpts | Landing page only |

Points to note:

- The ISU-ILCC landing page says 238 cells. Its README v2.0 and cell list both give 251.
- Both sets come from the same research group and share a chemistry, so UConn-ILCC tests a change of
  cell model, format, temperature and protocol. It is not a fully independent laboratory.
- The subset holds the complete reference tests of one random cell from each of 24 random conditions.
  Sizes, hashes and sampling are in `data/raw/isu_ilcc_rpt/SOURCE.json`, written by `fetch`.
- Three published records (test 0 of G11C1, G1C4 and G6C4) have about 90% repeated timestamps. They
  are excluded from fitting and kept as real examples of broken data.
- Oxford is a small stress test. Severson/MATR is on hold because no licence was found. NASA,
  RWTH, HNEI, Sandia and Stanford have not been verified.

## Zhu et al. NCM cells

[Zenodo 6379166](https://zenodo.org/records/6379166), CC BY 4.0. Two of the commercial 18650 cells
(25 °C and 45 °C, 1C discharge) were taken with byte-range requests, 10.6 MB in total. Used only as an
external case study (E09, E11, E13).

## CALCE CS2_8

One LCO cell from the [CALCE battery data page](https://calce.umd.edu/battery-data), 4.35 MB. The page
asks for citation and states **no licence**, so the data is used only on this computer and is not in
this repository or the Docker image. Citation: He, Williard, Osterman and Pecht, *Journal of Power
Sources* 196(23), 10314–10321, 2011. Results: [E12](model-evaluation.md).

| Checked, not used | Reason |
|---|---|
| Oxford Battery Degradation 1 | 254 MB, over the limit |
| NASA PCoE | Licence and format not verified |
| KIT 228-cell set | Too large |

## Papers, patents and standards

The [literature table](research/README.md) has 183 publications. Links and reading depth for the main
ones are in [research-plan.md](research-plan.md). Sensor documents are in
[battery-c-taxonomy.md](battery-c-taxonomy.md).

Vendor claims seen in search results, not independently checked: TWAICE advertises an
[insured accuracy guarantee](https://www.twaice.com/newsroom/twaice-guaranteed-accuracy-of-battery-analytics),
ACCURE [over 96% SOH accuracy](https://accure.net/battery-analytics/lifetime-manager) for two-year
predictions, Bosch [ageing prediction](https://www.bosch-mobility.com/en/solutions/software-and-services/battery-in-the-cloud/aging-prediction/)
up to eight years ahead, and Qnovo [cell-level monitoring](https://www.qnovo.com/technology). Too
little official material was found for Volytica. A feature missing from a website is not evidence
that a vendor lacks it.
