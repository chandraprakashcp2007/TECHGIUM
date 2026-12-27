# Free hosting without a server: Render, Neon and Vercel

For the owner. Terms were read on the providers' own pages on 2026-12-27 and can change.

| Part | Place | Plan |
|---|---|---|
| Pages | Vercel, <https://healthhalo-alpha.vercel.app> | Hobby |
| API, sign-in, models, alert worker | Render | Free web service |
| Accounts, sessions, alerts, notes, chat | Neon PostgreSQL | Free |

[Oracle](free-hosting.md) stays the better choice when you have an account: it never sleeps.

## Limits you will notice

| Limit | Effect |
|---|---|
| [Render sleeps after 15 minutes without visitors](https://render.com/docs/free) | The first visit then waits one to three minutes. The page says "Waking the server" and continues by itself. **Open the site a few minutes before you show it** |
| The alert worker sleeps too | No retries, calls or silence alarms while nobody visits |
| A tenth of a processor, 512 MB | Pages answer more slowly than on your computer. Server speech is left out; the browser's own voice is used |
| Render's disk is wiped at each restart | Backups made in **Admin** are downloaded by your browser. Keep that file |
| 750 hours a month at Render; [100 compute hours and 0.5 GB at Neon](https://neon.com/pricing) | Enough for a demo. Close tabs you do not use, or Neon pauses until next month |
| USB hardware | Cannot be connected to a cloud server. Use a computer or a Raspberry Pi for that |

Neither service needs a payment method for this. **If Render asks for one, stop**: something other than the free plan was
chosen.

## Set up

1. **Neon.** Sign up at [neon.com](https://neon.com/) and create a project: region **AWS Singapore**. Open **Connect**,
   switch **Connection pooling off**, and copy the connection string. It contains a password: paste it only into Render.
2. **Render.** In [the dashboard](https://dashboard.render.com/) choose **New → Blueprint**, pick `TECHGIUM` and the tested
   branch. The file [render.yaml](../render.yaml) sets the free plan. Paste the Neon string for `HEALTHHALO_DATABASE_URL`.
   Check that the page shows **Free**, then apply. The first build takes several minutes.
3. **Secret for Vercel.** In Render open the service → **Environment**, show `HEALTHHALO_ORIGIN_SECRET` and copy it. In
   Vercel open **healthhalo → Settings → Environment Variables** and save it as `ORIGIN_SECRET`. Set `BACKEND_URL` to the
   Render address, for example `https://healthhalo.onrender.com`. Then redeploy the newest deployment.
4. **First account.** In Render's **Environment** show `HEALTHHALO_INVITE`. On the site choose **Create an account**, name
   `owner`, and that code. Add the shown key to an authenticator app and **save the recovery key**.
5. Keep a private copy of `HEALTHHALO_SECRET_KEY`. Without it nobody can sign in, even with a backup.

Never put any of these values in a chat, a file or GitHub.

## Look after it

| Task | Do this |
|---|---|
| New version | Render → **Manual Deploy → Deploy a specific commit**, one whose checks are green |
| Go back | Render → **Events**, an earlier deploy → **Rollback** |
| Backup | **Admin → Back up database**. The file is SQLite and opens on any computer |
| Load a backup into an **empty** Neon database | On your computer: set `HEALTHHALO_DATABASE_URL`, `HEALTHHALO_SECRET_KEY` and `HEALTHHALO_MODE=production`, then `uv run python -m healthhalo restore --file FILE` |
| Move away from Render | The same backup file works on the [Oracle server](free-hosting.md) with `hh restore` |

A database that already holds data is never overwritten.
