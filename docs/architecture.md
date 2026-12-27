# Architecture and system design

HEALTHHALO is one Python process with a browser interface. It listens on this computer only unless it
is in production mode.

```mermaid
flowchart TB
  subgraph Data
    RAW[Published recordings] --> REC[Checked records]
    ARD[Arduino over USB] --> LINE[Line decoder]
    MOCK[Mock bench or replay] --> LINE
  end
  REC --> TRUST[Sensor checks]
  REC --> SOH[SOH model and interval]
  LINE --> BENCH[Live signal checks]
  TRUST --> GATE{DecisionShield}
  SOH --> GATE
  GATE -->|accepted| OBJ[Assessment with number]
  GATE -->|rejected| NONE[Assessment without number]
  OBJ & NONE --> INS[RUL, history, RootCause, passport]
  INS --> API[API with sign-in]
  BENCH --> ALERT[Alert engine] --> API
  INS --> ALERT
  API --> UI[Dashboard, HALO AI, reports, voice]
  ALERT --> OUT[Message adapters]
  OUT <-->|messages, delivery reports| EXT[SMS and call providers]
```

The main rule is structural: a rejected number is dropped at the gate, so nothing after it can show,
say or send it.

## Components

| Module | Purpose | State |
|---|---|---|
| `isu`, `zhu`, `calce`, `fetch`, `registry` | Datasets, checksums, download budget, sourced facts | Built |
| `splits`, `schema`, `manifest` | Leakage-safe folds, contracts, run records | Built |
| `telemetry`, `quality`, `trust` | Window features, 12 sensor checks, TrustCore dimensions | Built |
| `models`, `pipeline`, `risk`, `rul` | SOH models, intervals, tested risk score, RUL | Built |
| `gate`, `batteries` | DecisionShield: NORMAL, WARNING or ABSTAIN; refuses unknown batteries | Built |
| `coherence` | Prediction Coherence Audit | Built. Weak evidence, see E14 |
| `batteryc` | Battery-C: 19 simulated faults, 5 severities | Built, pilot version 0.1 |
| `service`, `insight`, `rootcause` | Assessments, history, evidence, passport | Built |
| `serial_link`, `live`, `calibrate` | Device protocol, reconnection, live checks | Built. No board tested |
| `frontend` | Pages served by another site: secret header, visitor address, body length | Built. Tested with a stand-in |
| `postgres` | The same storage on PostgreSQL, chosen by `HEALTHHALO_DATABASE_URL` | Built, tested on version 18 |
| `db`, `auth`, `totp`, `providers` | SQLite, accounts, message adapters | Built. Real providers untested |
| `alerts`, `messages`, `tamil`, `voice` | Alert engine, texts in three languages, speech | Built |
| `halo`, `textsearch`, `llm`, `assistant_contract` | HALO AI | Built. No language model tested |
| `api`, `server`, `documents`, `report`, `web` | Routes, reports, dashboard | Built |

## Alert flow

Detect → decide severity → record with origin and evidence → show in the app → queue each agreed
channel → retry up to 3 times → for an unanswered CRITICAL alert, one call per person after 120 s, at
most 2 an hour → confirmed emergency contacts → store every delivery result. Repeats within 10 minutes raise a counter instead of
sending again. Serial reading and message sending run on different threads.

## Decisions behind it

- **Grades are rules, not fitted to error.** In the pilot, grade did not track accuracy, so a grade
  only describes data quality.
- **Research code may see rejected predictions; the service may not return them.**
- **Mixed chemistry and mixed synthetic/real splits raise errors.** Cells that share a test condition
  stay together, because a cell-only split would still leak.
- **EOL belongs to the label definition, not the cell.**
- **SQLite, one file.** Enough for one computer. Several servers would need another database.
- **No front-end build step and no outside requests.** three.js is the only library, stored in
  `web/vendor`.
- **Text matching is written in NumPy.** Windows Application Control blocks one scikit-learn file on
  the development computer. The policy was left alone.

## Database

Schema version 4, in [db.py](../healthhalo/db.py). Later versions add steps and never rewrite old ones.

| Table | Holds | Private data |
|---|---|---|
| `users` | Name, Argon2id password hash, role, language, consent | Phone encrypted; keyed hash for lookup; last two digits. App secret encrypted; recovery key as keyed hash |
| `sessions` | Hashed token, CSRF token, times | |
| `challenges` | Hashed one-time code, purpose, attempts, expiry | |
| `contacts` | Up to 3 emergency contacts per user, confirmed by code | Phone encrypted; keyed hash; last two digits |
| `blocked_phones` | People who opted out for good | Keyed hash only |
| `audit` | Account and admin events | Never codes, passwords or numbers |
| `alerts` | Kind, severity, origin, evidence, acknowledgement | |
| `deliveries` | Channel, status, demo or production, tries, consent | |
| `passport_events` | Repairs, recalibration, inspections, notes | |
| `chat` | Questions and answers per user | Free text |

```mermaid
erDiagram
  users ||--o{ sessions : has
  users ||--o{ challenges : receives
  users ||--o{ contacts : names
  users ||--o{ deliveries : gets
  alerts ||--o{ deliveries : creates
  users ||--o{ chat : writes
  users ||--o{ passport_events : adds
```

Version 2 added contacts, opt-outs and provider references. It was tested on a copy of a version 1
database and keeps the data.

Telemetry recordings stay in files and experiment results in run folders.
