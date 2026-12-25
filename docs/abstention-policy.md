# Abstention policy

One rule: **if the reliability gate rejects a prediction, no channel can show, say or send the number.**

The rule is enforced by structure. Every channel reads a `HealthAssessment`
([schema.py](../healthhalo/schema.py)). A rejected assessment does not contain a hidden or flagged
value; construction fails if one is supplied. A channel has nothing to leak.

| Status | Health number | Reason required |
|---|---|---|
| `ISSUED` | Yes, with interval and provenance | No |
| `LIMITED` | Yes, with interval and provenance | Yes |
| `ABSTAINED` | Never | Yes |
| `REJECTED_INTEGRITY` | Never | Yes |
| `EXPIRED` | Never | Yes |
| `REVOKED` | Never | Yes |

## Channels

| Channel | When there is no number |
|---|---|
| Dashboard | Open ring, the words "Prediction withheld — insufficient reliable evidence", the reason, and what evidence is missing |
| Certificate | States "No reliable estimate is available" and the reason; no blank or zero value |
| Assistant | Explains the reason. Must not estimate, quote an older value or give a hint |
| Notifications | May say that no estimate is available; no value and no trend |
| Exports and API | Same object, same status; the estimate list is empty |
| Downstream decisions | Treat as unknown, never as healthy and never as failed |

## When to abstain

Missing required channels; input outside the validated scope; failed integrity check; insufficient
calibration support; sensor-quality or uncertainty limits exceeded. Pilot limits are in
[config/gate.yaml](../config/gate.yaml) and explained in
[decision 0002](decisions/0002-step2-protocol.md). They are engineering choices, not safety limits.

## Research access

Experiments need rejected predictions to measure silent failure. They stay in run artifacts and
research tooling, and never enter a `HealthAssessment`.

## Implemented and not implemented

Implemented and tested: the contract, the gate, the dashboard API, the evidence report and the
assistant response check. Not implemented: notifications, expiry, revocation and signatures. The contract cannot stop a developer from bypassing it with
`model_construct` or `model_copy`, so channel tests must check rendered output too.
