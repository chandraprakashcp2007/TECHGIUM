# Administrator manual

## Roles

| Role | Can do |
|---|---|
| Viewer | See everything except Admin, use HALO AI, acknowledge alerts |
| Engineer | Also start live sources, inject software faults, send recordings to alerts, add passport events |
| Admin | Also manage users, read the audit log, back up the database |

New accounts are viewers. In demo mode the first verified account is the administrator. In production
it is the name in `HEALTHHALO_ADMIN_USER`, and only when `HEALTHHALO_INVITE` is set. The last administrator cannot be removed or disabled.

## Daily work

- **Admin control center** shows users, errors since start, channels and the last 100 audit events.
- Change a role, then select **Save role**. **Disable** ends that person's sessions.
- **Back up database** writes a dated file to `data/app/backups`. Restore is described in
  [install.md](install.md).

## Accounts on a server

- Anybody may open an ordinary account (viewer). `HEALTHHALO_INVITE` is needed for the administrator's name. Change it
  if it leaks. Disable accounts you do not want in **Admin**.
- With sign-in by app, help somebody who lost both phone and recovery key: check who they are, then run
  `python -m healthhalo reset-authenticator NAME` on the server. Their next correct password shows a new key.

## Alert rules

Edit [config/alerts.yaml](../config/alerts.yaml) and restart. The bench limits belong to the resistor
circuit. For a real battery, limits must come from its maker's data. Do not guess them.

## Turning on real messages

Do this only with your own provider account and the agreement of the people who will be contacted.

1. Set up the provider as described in [deployment.md](deployment.md#sms-and-calls).
2. SMS starts working for people who agreed to SMS.
3. Calls also need `HEALTHHALO_CALLS=1`. They go only to people who agreed to calls, for CRITICAL
   alerts nobody has acknowledged. After that, confirmed emergency contacts are called.
4. Test with your own number first. This path has never been used with a real provider.

## Experiments

New runs go to a new folder in `artifacts/`. The dashboard shows the newest run of each experiment.
Changing the coverage or margin in `config/gate.yaml` needs E02 to be run again; the app says so.
