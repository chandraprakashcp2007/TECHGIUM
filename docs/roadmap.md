# Roadmap

Each step ends with a report and needs the owner's approval to continue.

| Step | Work | Gate to pass |
|---|---|---|
| **1. Foundation** | Documents, contracts, splits, manifests, synthetic data | Tests pass; report reviewed |
| **2. Pilot prototype** | ISU-ILCC subset, baselines, Battery-C pilot, gate, dashboard, report, mock serial | Done; see [results](results/step2.md) |
| **3. Full local system** | Accounts, alerts, HALO AI, voice, digital twin, RUL, external cells, reports | Done locally; see [tracker](MASTER_IMPLEMENTATION_TRACKER.md) and [results](results/step3.md) |
| **4. Release preparation** | External checks, provider adapters, Docker, CI, publication | See [tracker](MASTER_IMPLEMENTATION_TRACKER.md) |
| 5. Go live | Hosting account, SMS provider, preview, production | [Checks after deployment](deployment.md#check-after-deployment) pass |
| 6. Bench hardware | Arduino and Pi with a resistor circuit | [Test report](hardware-test-report.md) filled in; no batteries |
| 7. Confirm the finding | Library search, more cells, UConn-ILCC external test, one reference test per battery (E15) | Protocol committed before testing |
| 8. Battery test | The [selected cell](battery-selection.md) in a supervised laboratory | Laboratory signs the plan |

## Needs the owner

1. The rules of the next TECHgium round, from the portal's login.
2. An Oracle Cloud account for [free hosting](free-hosting.md). For real SMS and calls: a provider and DLT
   registration.
3. The bench parts in [hardware.md](hardware.md), and a computer that may run the Arduino IDE.
4. A battery laboratory for the cell test.
5. A native Tamil speaker to review [messages.py](../healthhalo/messages.py),
   [tamil.py](../healthhalo/tamil.py) and [halo.py](../healthhalo/halo.py).
6. Library access for the prior-art search, and approval for more data: UConn-ILCC is 7.6 GB.
7. A choice of [licence](decisions/0006-licence.md) for the project's own code.

## Open decisions

| ID | Question | Recommendation |
|---|---|---|
| D1 | Error tolerance that counts as a failure | Set from E01 label noise and user need, before testing |
| D2 | Is RUL in the first study? | SOH first; RUL second, because many labels may be censored |
| D3 | What is the model's input? | **Settled for the pilot:** 4.0-3.6 V window of the C/2 discharge; label from the C/5 discharge |
| D4 | Competition deadline, if any | Owner to confirm; decides how much of steps 4-5 fits |
| D5 | First user | A technical evaluator such as a fleet or used-EV assessor |
| D6 | Contribute to MuViS-C or build separately? | Decide after reading its code and licence |

## Risks

| Risk | Severity | Likelihood | Response | Owner |
|---|---|---|---|---|
| A closer paper or patent exists | High | Medium | Library search before modelling | Owner and agent |
| Too few independent conditions for a risk guarantee | High | High | Paired comparisons; no low-risk claims | Agent |
| Capacity is already in the model input | High | High | Resolve D3 first | Agent |
| Severity levels lack evidence | High | High | Label unsourced levels; ask battery engineers | Owner and agent |
| Main fault type cannot be detected | Medium | High | Report as a finding | Agent |
| Both datasets share one laboratory group | Medium | Certain | State it; seek an independent set | Agent |
| Scope grows beyond the research | High | High | Step gates | Owner |
| Certificate mistaken for accreditation | High | Medium | Say so on every certificate | Owner and agent |
