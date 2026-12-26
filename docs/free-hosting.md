# Free hosting on Oracle Cloud

For the owner. Terms were read on the providers' own pages on 2026-12-26 and can change.

## Which provider

| Option | Cost | Data survives a restart | Always on | Decision |
|---|---|---|---|---|
| **Oracle Cloud Always Free server** | ₹0 | Yes, on its disk | Yes, see limits | **Chosen** |
| Google Cloud e2-micro | About $3.65 a month: a public address is [free for one hour a month only](https://cloud.google.com/vpc/network-pricing) | Yes | Yes | Rejected |
| Hugging Face Docker Space | [Needs a paid plan](https://huggingface.co/docs/hub/spaces-overview) | No | Sleeps | Rejected |
| Render free service | ₹0 | **No**, [files are lost](https://render.com/docs/free) | Sleeps after 15 minutes | Rejected as it is |
| Render free service with a [Neon](https://neon.com/pricing) database | ₹0, no card at Neon | Yes, in Neon | Sleeps; about 1 minute to wake | Fallback. HEALTHHALO would first have to be moved from SQLite to PostgreSQL. **Not built** |

## What stays free

From [Oracle's list](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm),
in your home region only:

| Resource | Free allowance | We use |
|---|---|---|
| A1 (Arm) server | 2 OCPU and 12 GB of memory in total | 1 OCPU, 2 GB |
| Disk | 200 GB, 5 disk backups | About 50 GB, no disk backups |
| Traffic out | 10 TB a month | Very little |
| Public IPv4 address of the server | No charge listed for the server's own address | 1 |
| Web name and certificate | sslip.io and Let's Encrypt, both free | 1 |

**Honest limits**

- Oracle [asks for a credit or debit card](https://www.oracle.com/cloud/free/faq/) to check who you are. It may
  place a temporary hold. Prepaid and virtual cards are refused.
- **Never select "Upgrade" or "Pay As You Go".** Without it, Oracle cannot bill you. New accounts also get a
  30-day trial credit; when it ends, only Always Free resources stay.
- Oracle may take back a server that is idle for 7 days: CPU, network **and** memory all below 20%. A 2 GB server
  should stay above 20% memory. Check it in the console after a week. More memory would make this worse.
- Free servers can be sold out in a region. Then try another availability domain, or later.
- Nobody can promise that a free offer lasts for ever. Keep a backup outside Oracle.

## Set up

1. Create an account at [oracle.com/cloud/free](https://www.oracle.com/cloud/free/). Choose the home region
   carefully; it cannot be changed. An Indian region is closest.
2. Open **Compute → Instances → Create instance**.
3. Image: **Ubuntu 24.04**. Shape: **Ampere, VM.Standard.A1.Flex, 1 OCPU, 2 GB**. Check that the page says
   "Always Free-eligible".
4. Network: create a new public subnet and assign a public IPv4 address.
5. SSH keys: let Oracle make one and **save the private key**, or paste your own public key.
6. Advanced options → Management → cloud-init script: paste
   [cloud-init.yaml](../deploy/server/cloud-init.yaml).
7. Create. Then open the subnet's security list and add two **ingress** rules: source `0.0.0.0/0`, TCP, ports
   `80` and `443`. Leave port 22 as it is. Open nothing else.
8. Wait about 10 minutes. The address is your server's IP with dashes, for example
   `https://203-0-113-5.sslip.io`.

If the ports were opened after the setup, the certificate can take some minutes more.

## First sign-in

1. Connect: `ssh -i your-key ubuntu@YOUR-IP`, then `sudo hh invite`. It shows the invitation code.
2. Open the address, choose **Create an account**, use the name `owner` and the invitation code.
3. Add the shown key to an authenticator app and **save the recovery key**. This account is the administrator.
4. Run `sudo hh new-invite`, so that the first code no longer works. Nobody can register without a code.
5. Copy the settings to a safe place, not into a chat or GitHub: `sudo cat /opt/healthhalo/.env`. Without
   `HEALTHHALO_SECRET_KEY`, a backup cannot be used.

## Look after it

| Task | Command on the server |
|---|---|
| State, address, version, newest backup | `sudo hh status` |
| Backup now. It also runs every day, is checked, and 14 are kept | `sudo hh backup` |
| Put a backup back. The replaced database is kept | `sudo hh restore FILE` |
| Update to a commit | `sudo hh deploy FULL-COMMIT-NUMBER` |
| Undo the last update | `sudo hh rollback` |
| Logs | `sudo docker logs --tail 100 healthhalo-healthhalo-1` |

`hh deploy` refuses a commit whose GitHub checks have not all passed. It makes a backup first and goes back
by itself when the new version does not start. A health check runs every 5 minutes and restarts the program
after three failures. Nothing is deployed automatically.

To serve the pages from Vercel as well, see [vercel.md](vercel.md).

## If the server is lost

1. Keep copies outside Oracle. On your own computer, every week:
   `ssh -i your-key ubuntu@YOUR-IP sudo hh export`, then
   `scp -i your-key ubuntu@YOUR-IP:healthhalo-latest.db .`
2. Create a new server with the same steps.
3. Put the old `HEALTHHALO_SECRET_KEY` into `/opt/healthhalo/.env`.
4. Copy the backup to the server and run `sudo hh restore healthhalo.db`.
5. The new server has a new IP, so the address changes too.
