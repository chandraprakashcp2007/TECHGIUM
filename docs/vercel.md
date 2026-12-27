# Pages on Vercel, server on Oracle

For the owner. Vercel's pages were read on 2026-12-26 and can change.

> **The pages are online. The server is not, so sign-in does not work yet.** Forwarding was tested on Vercel itself
> with a test server: the secret arrives, a forged one is replaced, cookies and errors pass unchanged, and answers
> are not cached.

```mermaid
flowchart LR
  B[Browser] -->|HTTPS| V[Vercel: pages and pictures]
  B -->|HTTPS, /api| V
  V -->|HTTPS, /api and a secret header| O[Oracle server: Caddy, HEALTHHALO]
  O --> D[(Database on its disk)]
```

## What runs where

| Part | Place | Why |
|---|---|---|
| Pages, 3D scene, styles | **Vercel** | Plain files. No server needed |
| API, sign-in, models, HALO AI | Oracle | One long-running program. It keeps rate limits and live sessions in memory |
| Database, backups | Oracle | SQLite needs a disk that stays. [Vercel functions have none](https://vercel.com/docs/functions/runtimes) |
| Alert worker, retries, calls | Oracle | Must run without visitors. A function stops after each request |
| Provider reports, opt-out links | Oracle address | They go straight to the server |

The server also keeps serving its own pages, so both addresses work. If Vercel stops, use the Oracle address.

## Why this is safe

- The browser talks to **one** site. Vercel forwards `/api`, so no cross-origin access (CORS) is opened, and the
  session cookie stays HttpOnly, Secure and SameSite=Strict.
- Vercel adds a secret header to forwarded requests, as
  [Vercel recommends](https://vercel.com/docs/rewrites). Only with it does the server believe the visitor's
  address and the other site's origin. Without it, commands from that site are refused.
- The secret is an environment variable at Vercel. The build refuses to write it into any file.
- Forwarded answers are never cached: the server says `no-store`, and Vercel's cache is switched off for `/api`.
- **Passwords and codes pass through Vercel**, encrypted on both ways but readable by Vercel in between. If you do not
  want that, use the Oracle address only.

## Cost: ₹0 on the Hobby plan

| Rule | Meaning |
|---|---|
| [Personal or non-commercial use only](https://vercel.com/legal/terms) | Fits a student project. A product or paid service needs another plan |
| [Included each month](https://vercel.com/docs/plans/hobby): 1,000,000 requests, 100 GB to visitors, 10 GB from the server | An open page asks for alerts every 5 seconds, about 520,000 requests a month if it is never closed. **Close pages you do not use** |
| Over the limit | Vercel [can pause the site](https://vercel.com/docs/limits/fair-use-guidelines), up to 30 days or more |

Do not start a Pro trial, and do not add a payment method.

## Current state

| Item | State on 2026-12-26 |
|---|---|
| Vercel project | `healthhalo`, Hobby plan |
| Address | <https://healthhalo-alpha.vercel.app> |
| Pages | Online, identical to the commit |
| Sign-in and data | **Not working yet.** There is no server to forward to. The page says so |

## Connect the server

Do this after the [Oracle server](free-hosting.md) works.

1. On the Oracle server run `sudo hh frontend https://healthhalo-alpha.vercel.app`. It prints two lines.
2. In Vercel open **healthhalo → Settings → Environment Variables**. Replace the values of `BACKEND_URL` and
   `ORIGIN_SECRET` with them. Do not copy a space or line break; the build refuses that. Never put the secret in a
   file, a chat or GitHub.
3. **Deployments →** newest one **→ Redeploy**.

## If you import the project again

| Setting | Value |
|---|---|
| Repository | Choose **TECHGIUM** in the list "Import Git Repository" |
| Branch | `main`, after it holds the tested commit |
| Root Directory | Leave it at the top of the repository (`./`) |
| Framework | Other. [vercel.json](../vercel.json) sets it |

Do **not** paste the repository address into "third-party Git repository", and do not use a "Deploy" or "Clone" button. That
makes a **copy** of the repository that never receives updates. On 2026-12-26 this gave the copy `techgium_kiot`. It
held an older `main` without `vercel.json`, so Vercel took the project for a Python server and stopped with
`FASTAPI_ENTRYPOINT_NOT_FOUND`. Do not add a FastAPI entry point to get past this error.

The pages are in `healthhalo/web`, but that folder cannot be the Root Directory: the build script and its settings are
outside it. Python files are never sent, see [.vercelignore](../.vercelignore). Only `main` is deployed automatically.

## Check after deployment

From a copy of the project on your computer. The invitation code comes from `sudo hh invite`.

```
INVITE=... node tests/browser/frontend.mjs https://healthhalo-alpha.vercel.app shots
```

It opens an ordinary account, signs in with app codes, visits pages, refreshes, signs out and in again. Disable the
account `browser-…` in **Admin** afterwards. Then restart the server with
`sudo docker restart healthhalo-healthhalo-1` and sign in again with your own account: it must still be there.

## Change or undo

| Task | Do this |
|---|---|
| New version | Merge a tested commit into `main`; run `sudo hh deploy COMMIT` on the server. Both should have the same commit |
| New secret | Step 2 again, change `ORIGIN_SECRET`, redeploy. Sign-in through Vercel fails in between |
| Go back | Vercel: **Deployments**, choose the earlier one, **Instant Rollback**. Server: `sudo hh rollback` |
| Stop using Vercel | Delete the project there. The Oracle address still works |
