# Security report

Reviewed internally on 2026-12-26. Checks were code review, automated tests, planted faults and a browser
run by the developer. **No independent penetration test has been done.**

## Threat model

| Worth protecting | Who might attack | Where they can reach it |
|---|---|---|
| Phone numbers of users and their contacts | Data thief, stolen server or backup | Database file, backups, logs |
| Accounts and the administrator role | Password guesser, someone at a shared computer | Sign-in, codes, sessions |
| Honest health results | Someone hiding a weak battery | Sensor wiring, USB line, recordings |
| The owner's SMS and call bill | Bot that requests codes | Sign-up, resend, contacts |
| People who never agreed to be called | A user who enters someone else's number | Contacts |
| Provider keys and the secret key | Anyone who reads code or an image | Repository, image, settings |

**Trust boundaries:** browser to server, provider to server (webhooks), Arduino to Pi, server to
database file, and the hosting company, which can read everything the server can.

**Not defended:** a person with control of the server, a hosting company acting badly, SIM swapping, and
a sensor that is wrong by a constant amount. The last one is a finding, not only a gap:
[model evaluation](model-evaluation.md).

## Findings of this review

| # | Severity | Finding | State |
|---|---|---|---|
| 1 | High | In production, whoever first registered the administrator's name became administrator | **Fixed.** Needs the invitation code |
| 2 | Medium | Database, backups, logs and recordings could be read by other users of a Linux server | **Fixed.** Files are readable by their owner only |
| 3 | Medium | SMS was the only second check. It can be intercepted and needs a paid provider | **Fixed.** The free server uses an authenticator app |
| 4 | Low | The security token was compared in a way that could leak timing | **Fixed** |
| 5 | Low | One secret key encrypts and signs, and there is no tool to change it | Open. A leak means new accounts |
| 6 | Low | Styles may be inline in the content policy. Scripts may not | Accepted. Charts need it |
| 7 | Low | Backups stay on the same disk and are not encrypted as a whole | Open. Copy them off the server |

No critical finding. None of high severity is open.

| Area checked | Result |
|---|---|
| Sign-in, roles, sessions, passwords | See protections below; finding 1 |
| One-time codes and rate limits | Limits hold. After 20 wrong app codes in a day an account must wait |
| CORS, CSRF, script and SQL injection | No cross-origin access is offered; every query uses parameters; no `innerHTML` or `eval` |
| Server-side requests (SSRF) | No route accepts an address. Provider and language-model addresses come from settings |
| Uploads | One type: WAV, size and format checked, kept in memory |
| Webhooks | Signed or keyed; can only change a delivery status |
| Serial port | Only `COM…`, `/dev/ttyACM…` or `/dev/ttyUSB…`, engineers only |
| Headers and HTTPS | Set by the app; TLS by the host. **HTTPS was never tested on a public server** |
| Errors | Visitors see a short text, never a trace |
| Dependencies | 43 packages, none with a known vulnerability in OSV |

## Protections

| Risk | Protection | Tested |
|---|---|---|
| Stolen database | Argon2id passwords; encrypted phones; hashed codes and session tokens | Yes, raw file searched |
| Guessing passwords | Lock for 15 min after 5 failures; limits per address | Yes |
| Guessing codes | 6 digits, 5 min, 5 tries, single use, 30 s between codes, 6 per hour | Yes |
| Finding out who has an account | Same message for a wrong name, password or phone. Password recovery answers alike in production | Yes |
| Stolen session | HttpOnly, SameSite=Strict cookie; ends after 1 h idle or 12 h; Secure flag with HTTPS | Yes |
| Commands from other websites | CSRF token, Origin check, Host check | Yes |
| Script injection | Text-only page building, escaped reports, strict content policy, no outside scripts | Yes |
| SQL injection | Parameters in every query | Yes |
| Too much access | Roles checked on the server for every changing route | Yes, every private route |
| Large or malformed input | Size limits, strict schemas, WAV checks | Yes |
| Message abuse | Opt-in per channel, checked again before sending; call limit; second switch for calls | Yes |
| Codes in logs or replies | Never logged; shown on screen only in demo mode | Yes |
| Demo mode exposed to a network | Refuses any address except this computer | Yes |
| Forged delivery reports | Twilio signature; a separate secret key in the address for MSG91 and Exotel; reports can only change a delivery status | Yes |
| Calls to people who did not agree | A contact must give back a code first; agreement is read again before each call; opt-out is permanent | Yes |
| Code requests that run up a bill | Limits per address and per phone; at most 200 codes a day, contact invitations included | Yes |
| Secrets in the repository or image | Allow-list for the image, ignore rules, secret scan | Yes |
| Production without SMS or app sign-in | Refuses sign-in | Yes |
| Pages on another site (Vercel) | Its origin and the visitor address are believed only with a secret header; no CORS is opened | Yes, with a stand-in |
| Strangers opening accounts | Allowed. At most 100 a day without an invitation; the administrator's name needs the invitation | Yes |
| Codes shown on the page (`HEALTHHALO_DEMO_OTP`) | **For demonstrations only: the password is then the only protection.** Off by default. Never resets a password, never makes an administrator, never counts as a verified phone, never used for accounts confirmed by SMS or an app | Yes |
| Guessing app codes | Each code works once, one step of clock error, 20 wrong codes a day | Yes |
| Lost phone or password with app sign-in | Recovery key of 128 bits, used once, stored as a keyed hash; signs out every session | Yes |

27 faults were planted in copies of the code, such as removing the CSRF check or the consent check.
The tests or a second safeguard stopped every one, after four missing tests were added.

## Messages and calls

| Channel | State |
|---|---|
| SMS | MSG91 (India) and Twilio adapters, tested with a stand-in only. **Never sent** |
| Phone calls | Exotel (India) and Twilio adapters, tested with a stand-in only. **Never made** |
| E-mail | SMTP adapter written. The app collects no e-mail address, so it is a demo only |
| Demo mode | Everything is recorded as SIMULATED and stays on this computer |

No free service was found that can legally send sign-in codes to Indian numbers without the owner
signing up:

- Commercial SMS in India needs [DLT registration](https://www.smsgatewayhub.com/dlt-registration) of
  the business, sender name and each text.
- The [Twilio trial](https://www.twilio.com/docs/usage/trials) lasts 30 days and reaches only numbers
  you have verified. [Calls to India](https://www.twilio.com/en-us/guidelines/in/voice) come from
  foreign numbers.
- [Fast2SMS](https://www.fast2sms.com/otp-sms) advertises a small test credit after sign-up.

These pages were read on 2026-12-25. Prices and rules change.

## Remaining risks

- In demo mode, anyone at the computer can read the code. Demo mode is not a login for real data.
- Without `HEALTHHALO_SECRET_KEY`, demo mode keeps its key in the data folder, beside the database.
- Rate limits per address are kept in memory and reset at restart. Account locks are stored.
- SMS codes can be intercepted through SIM swapping. The authenticator app avoids this.
- An authenticator code can still be given away on a fake page. Passkeys would prevent that.
- SQLite is not encrypted as a whole. Chat text and usernames are readable in the file.
- Dependencies are pinned. On 2026-12-26 the public OSV database listed no known vulnerability for the
  43 Python packages or three.js 0.188.0. Repeat with `scripts/check_dependencies.py`.
- The Arduino link has a checksum against accidents, not against tampering.
