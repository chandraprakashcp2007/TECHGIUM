# Pages on Vercel, server on Oracle

For the owner. Vercel's pages were read on 2026-12-26 and can change.

> **Not deployed yet.** The setup was tested with a stand-in for Vercel, not on Vercel itself.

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

## Set up

Do this after the [Oracle server](free-hosting.md) works and `main` holds the tested commit.

1. At [vercel.com/new](https://vercel.com/new), sign in with GitHub, choose **Hobby** and import `TECHGIUM`. Note the
   project name; the address will be `https://NAME.vercel.app`.
2. On the Oracle server run `sudo hh frontend https://NAME.vercel.app`. It prints two lines.
3. In Vercel, add both as **Environment Variables** for Production: `BACKEND_URL` and `ORIGIN_SECRET`. Mark the second
   one as sensitive. Never put them in a file, a chat or GitHub.
4. Select **Deploy**. Leave all build settings as they are; [vercel.json](../vercel.json) has them.
5. If the final address differs from the name you used in step 2, run step 2 again and update the variable.

A build without the variables stops with a clear message. Only `main` is deployed; other branches are not.

## Check after deployment

From a copy of the project on your computer. The invitation code comes from `sudo hh invite`.

```
INVITE=... node tests/browser/frontend.mjs https://NAME.vercel.app shots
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
