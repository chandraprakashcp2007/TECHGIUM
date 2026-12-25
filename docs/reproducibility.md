# Reproducibility and experiment tracking

## Every run writes `manifest.json`

Run ID, experiment ID, time, seed, configuration, Git commit and whether the tree was dirty, Python
version, platform, `uv.lock` hash, input and output hashes, synthetic flag, and limitations. User and
machine names are not recorded.

A number may appear in a paper, README or screen only with a run ID from a **clean commit**. The
manifest records a dirty tree but does not block it, so this is a review rule for now. The step 2
pilot predates the first commit, so its numbers are provisional.

## Rules

1. **Raw data is read-only.** Record its hash on arrival and compare with the publisher's checksum.
2. **Split by condition** with `split_by_condition`, and save the split. `check_split` raises
   `LeakageError` when a cell or condition crosses a split.
3. **Freeze before testing.** Write hypotheses, thresholds, metrics and exclusions in
   `docs/decisions/` and commit before opening test data.
4. **UConn-ILCC is opened once,** after the ISU-ILCC analysis is frozen.
5. **Fit everything on training or calibration data,** including scaling, imputation and thresholds.
6. **Bootstrap over conditions,** not rows. State the number of conditions beside each interval.
7. **Report every fault family tested,** including those with no effect.
8. **Do not edit results.** A rerun gets a new folder; writers refuse to overwrite.

## Experiment folders

`experiments/<ID>_<name>/` holds code and, later, its frozen protocol. Outputs go to `artifacts/`,
which Git ignores; the manifests of published runs will need a permanent home before a paper.

| ID | Purpose | State |
|---|---|---|
| S00 | Maths audit by simulation | Run |
| E01 | Label uncertainty | Planned, step 3 |
| E02 | Baselines on clean data | Pilot run, 24 cells |
| E04 | Battery-C, with coverage and abstention under corruption | Pilot run, 24 cells |
| E05, E06 | Full coverage and abstention study | Planned, step 4 |
| E07 | Model comparison, learned risk score, history check | Run, 24 cells |
| E08 | Remaining useful life | Run, 22 cells |
| E09 | Two external cells, frozen models | Run, case study |
| E10 | HALO AI understanding | Run, 58 questions |
| E11 | Interval width on unfamiliar cells | Run, added after the protocol |
| E03 | External test on UConn-ILCC | Planned, step 4 |

IDs follow Part 17 of the brief.
