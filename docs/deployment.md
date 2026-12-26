# Production deployment

For the person who will run HEALTHHALO on a server. Local use is in [install.md](install.md).

**Free hosting with step-by-step setup: [free-hosting.md](free-hosting.md).** The rest of this page is for other
servers and for SMS.

## What you need first

| Need | Why | Who |
|---|---|---|
| A server or hosting account | The database needs a disk that survives restarts | Owner |
| A way to sign in: an SMS provider, **or** [sign-in by app](#sign-in-without-sms) | Two checks are needed for every sign-in | Owner |
| With SMS: DLT registration and approved templates | Required for commercial SMS in India | Owner, as a registered business |
| Privacy notice and advice on India's data-protection law | Phone numbers are personal data | Owner |

**With neither, production starts and answers health checks, but nobody can sign in.** Demo
mode refuses to run on a public address, because it shows codes on screen.

## Settings

All settings are listed in [.env.example](../.env.example). The required ones:

| Name | Value |
|---|---|
| `HEALTHHALO_MODE` | `production` |
| `HEALTHHALO_SECRET_KEY` | Made with the command in `.env.example`. Store a copy outside the server |
| `HEALTHHALO_ADMIN_USER` | The username that becomes administrator at its first complete sign-in |
| `HEALTHHALO_INVITE` | A code you invent and give to people who may open an account. **Without it nobody becomes administrator**, because a stranger could take the name first |
| `HEALTHHALO_PUBLIC_URL` | `https://your-address`. Render sets this by itself |
| `HEALTHHALO_MSG91_KEY`, `_CODE_TEMPLATE`, `_ALERT_TEMPLATE` | From MSG91. Not needed for sign-in by app |

Enter secrets only in the hosting service's own settings page or in `.env`. Never commit them.

## Sign-in without SMS

Set `HEALTHHALO_SIGNIN=app` and an invite of at least 16 characters. The owner
approved this for production on 2026-12-26.

- People sign in with a password and a 6-digit code from an authenticator app on their phone. This is a
  real second check: the code is made on the phone and nothing is sent.
- At the first sign-in the page shows a key for the app and a recovery key. The recovery key replaces a
  forgotten password or a lost phone, once.
- No phone number is asked for, so SMS and call alerts to that account are not possible. Alerts in the
  page still work.
- If somebody loses both, the operator runs `python -m healthhalo reset-authenticator NAME` on the server,
  after checking who is asking.
- Accounts made with SMS need the same command once after switching. Accounts made with the app cannot
  sign in after switching back to SMS.

## Docker on your own server

```
cp .env.example .env        # then fill it in
docker compose -f deploy/compose.yaml --env-file .env up -d --build
curl http://127.0.0.1:8765/api/health
```

The server listens only on the machine itself. Put Caddy or nginx with a certificate in front. The
container runs as an ordinary user with a read-only file system. The database is in the volume
`app-data`. Database updates run at start, only add to the database, and each runs as one transaction.

Run **one** container. Sign-in limits and live sessions are held in one process.

## Render

**This costs money**, so it was not used. The owner requires hosting without charges.

[render.yaml](../render.yaml) prepares one paid service with a 1 GB disk in Singapore. Free services
[lose their files](https://render.com/docs/free) and [disks need a paid
service](https://docs.render.com/disks), so a free plan would delete all accounts at each restart.

1. Sign in to Render, choose **New → Blueprint** and select this repository. Read the price before you
   accept. Name this first service as your preview.
2. Enter the secrets it asks for.
3. Deploy the commit whose checks are green.
4. Run the checks below on the preview.
5. Create the production service the same way, with **its own** secret key and disk.

`HEALTHHALO_PROXIES` in the file is an assumption about Render's internal addresses. Check it on the
preview: use up the sign-in limit from one network, then try from a phone on mobile data. If the phone
is blocked too, the setting is wrong and all visitors share one limit.

## SMS and calls

**MSG91 (SMS)**

1. Register your business, sender name and both texts on a DLT portal.
2. Create two Flow templates in MSG91: one code template with the variable `otp`, one alert template.
3. Set the three `HEALTHHALO_MSG91_…` values.
4. Run `python -m healthhalo webhook-urls` on the server. Enter the MSG91 address as the
   [delivery webhook](https://msg91.com/help/webhook-new/how-to-receive-otp-delivery-reports-via-webhook).
   The address contains a key, so keep it private.

**Exotel (calls)**

1. Complete Exotel's verification and get a caller number.
2. Make one call flow in English and one in Tamil that plays the alert.
3. Set the `HEALTHHALO_EXOTEL_…` values. Calls stay off until `HEALTHHALO_CALLS=1`.

**First real test.** Use your own phone, with your own agreement. Request one code, check that it
arrives and that the status becomes DELIVERED. Then agree to calls in Profile, raise one test alert and
leave it for two minutes. Write down the date and the provider's reference. Until then this path is
**not verified**. Both providers charge per message; ask them for the current price.

## Check after deployment

| Check | Expected |
|---|---|
| `GET /api/health` | `{"status": "ok"}` and mode `production` |
| Open the address with `http://` | Goes to HTTPS (done by the hosting service) |
| Any data route without signing in | 401 |
| Create an account without the invite | Refused |
| Create an account | With SMS: a real code arrives and is not on the page. With the app: the app's code works |
| Pages, HALO AI, one report | Work |
| Restart the service, sign in again | The account is still there |
| Log | No codes, phone numbers or keys |

`scripts/production_check.py` runs this journey against a local stand-in for the SMS provider. It is
for test servers only.

## Back up, restore, roll back

```
docker compose -f deploy/compose.yaml exec healthhalo .venv/bin/python -m healthhalo backup --out data/app/backups/before.db
```

Copy the file off the server. To restore, stop the service, then run `restore --file …` in a one-time
container, as the [CI workflow](../.github/workflows/ci.yml) does. Keep the secret key apart from the
backup; one is useless without the other.

To roll back, redeploy the earlier commit. If the update changed the database version, restore the
backup made before it, because an older program refuses a newer database.
