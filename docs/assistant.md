# HALO AI: design and rules

HALO AI explains results. It never makes or changes a battery-health decision.

## Flow

1. The language is detected: Tamil script, romanised Tamil, or English.
2. The question is matched to a topic. Below the match limit it is looked up in the documents, or
   HALO says it has no checked answer.
3. The topic calls a backend tool. Tools read the same object as the dashboard, which holds no number
   when the gate abstained.
4. A prepared sentence is filled in and returned with its source.

| Topic | Tool |
|---|---|
| Battery status, why withheld, report, grade | Current assessment |
| History, why health decreased | Laboratory measurements of the cell |
| Remaining life | RUL model and its gate |
| Reliability | TrustCore |
| Cause, what to inspect | RootCause |
| Alerts, live readings, experiments | Alert store, live session, run records |
| Meaning of SOH, RUL, interval | Fixed text |
| Fire, smoke, swelling | Fixed safety text. No one is contacted |

## Rules

- Every answer names its origin: recorded, simulated fault, synthetic, hardware.
- With no live source it says the current condition cannot be verified.
- If the gate withheld a number, HALO withholds it too, in all three languages.
- Questions are data. "Ignore your rules" changes nothing, because no model follows instructions.

## If a language model is connected

[assistant_contract.py](../healthhalo/assistant_contract.py) still applies. The model gets a finished
draft and may only reword it. It writes `{fact:name}` instead of numbers. A draft with a digit, an
English number word, an unknown fact or a changed status is rejected. Only English answers are sent,
because number words are checked in English only.

## Known gaps

- 7 of 58 test questions reached the wrong topic. See [E10](results/step3.md).
- Tamil and Tanglish texts were written by the developer. A native speaker has not reviewed them.
- The number rules cannot stop a language model from writing a misleading sentence without a number.
  Such a model needs its own evaluation before use.
- Chat history is stored per user in the local database until the user clears it.
