# API

JSON over HTTP on `http://127.0.0.1:8765`. Production uses your HTTPS address.
Every route needs a signed-in session unless marked open.
Every `POST` after sign-in needs the `X-CSRF-Token` header with the token from `/api/auth/me`.
Unknown fields are refused. Interactive API pages are switched off.

`{pick}` means `cell`, `rpt`, and optional `family`, `level` (0–5) and `seed` for a simulated fault.

| Route | Purpose | Role |
|---|---|---|
| `GET /api/health` | Status, version, mode | Open |
| `POST /api/auth/register`, `login` | `username, password, country, phone` → challenge. `invite` is optional. With `HEALTHHALO_DEMO_OTP=1` the reply holds `demo_code`. With sign-in by app: no phone, and `setup` at the first sign-in | Open |
| `POST /api/auth/verify` | `challenge, code` → session cookie | Open |
| `POST /api/auth/resend`, `recover`, `reset` | New code; password recovery | Open |
| `POST /api/auth/recovery-key` | `username, recovery_key, password` → the next key | Open |
| `POST /api/profile/app`, `/api/profile/app/confirm` | `password` → app secret; `code` → app is on, new recovery key | Any |
| `GET /api/auth/me` | Current user, mode, sign-in method | Open |
| `POST /api/auth/logout` | `everywhere` ends all sessions | Any |
| `POST /api/profile` | Language and consent | Any |
| `GET /api/security` | Own sessions and account events | Any |
| `GET /api/status`, `cells`, `families`, `datasets` | Setup, recordings, faults, registry | Any |
| `GET /api/assess?{pick}` | One assessment | Any |
| `GET /api/full?{pick}` | Assessment with TrustCore, RootCause, history check, RUL | Any |
| `GET /api/history/{cell}` | All tests of a cell | Any |
| `GET /api/passport/{cell}` | LifeCycle Passport | Any |
| `POST /api/passport/{cell}` | Add `kind, happened_on, detail` | Engineer |
| `GET /api/report?{pick}` | Battery Health Evidence Report (HTML) | Any |
| `GET /api/documents/{kind}?{pick}` | `sensor`, `rootcause`, `rul`, `passport`, `alerts`, `experiments` | Any |
| `GET /api/experiments`, `/{id}` | Runs and metrics | Any |
| `GET /api/live?since=n` | Live samples, events, device status | Any |
| `POST /api/live/start`, `stop`, `inject` | Mock, replay or serial source; software fault | Engineer |
| `GET /api/alerts` | Alerts, own deliveries, rules | Any |
| `POST /api/alerts/evaluate`, `test` | Alert from a recording; test alert | Engineer |
| `POST /api/alerts/{id}/acknowledge`, `shown` | Mark as seen | Any |
| `GET /api/contacts`, `POST /api/contacts` | Own emergency contacts; invite one | Any |
| `POST /api/contacts/{id}/confirm`, `remove` | Contact's code; delete | Any |
| `GET /stop/{token}`, `POST` | Page where a contact opts out for good | Open, needs the link |
| `POST /api/webhooks/{twilio,msg91,exotel}` | Delivery reports from a provider | Provider signature or key |
| `GET /api/batteries` | Battery configurations and their status | Any |
| `GET /api/coherence/{cell}` | Prediction Coherence Audit | Any |
| `GET /api/live/recording` | Readings of the current session as CSV | Any |
| `GET /api/chat`, `POST /api/chat`, `/clear` | HALO AI | Any |
| `GET /api/voice`, `POST /api/voice/speak`, `listen` | Speech in and out (WAV) | Any |
| `GET /api/admin`, `POST /api/admin/users/{id}`, `/backup` | Users, audit, system | Admin |

| Status | Meaning |
|---|---|
| 401 | Not signed in |
| 403 | Role too low, missing CSRF token, or request from another website |
| 413, 422 | Too large, or not valid |
| 429 | Too many attempts; wait |
| 503 | Data, voice model or SMS provider not available |
