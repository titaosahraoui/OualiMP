# OualiMP operations runbook

How to install OualiMP on its server, put it into service, keep it updated and backed up, restore it, and keep working through an outage. Every command runs on the server, from the repository folder (`/opt/oualimp` below), unless it says otherwise.

To shorten the commands, set this once per shell:

```sh
cd /opt/oualimp
export GIT_SHA=$(git rev-parse --short HEAD)   # the deployed commit; compose.prod.yml refuses to run without it
DC="docker compose -f infrastructure/docker/compose.prod.yml --env-file infrastructure/docker/.env"
```

## 1. Server prerequisites

1. A Linux VPS (2 vCPU, 4 GB RAM, 40 GB disk is plenty for about 100 users) with a public IP address.
2. A DNS `A` record for the chosen domain (e.g. `erp.example.dz`) pointing at that IP. Ports **80** and **443** must be open: Caddy gets the TLS certificate on its own.
3. Docker Engine with the Compose plugin: `docker compose version` must work.
4. `git`, `cron`, and `rclone` for the off-site backup copy.
5. An off-site backup destination that rclone can reach: an S3-compatible bucket, or SFTP on another machine. Run `rclone config` once and note the remote name, e.g. `offsite`. Test it with `rclone lsd offsite:`.

## 2. First install

1. `sudo git clone https://github.com/titaosahraoui/OualiMP.git /opt/oualimp && cd /opt/oualimp`
2. `cp infrastructure/docker/.env.example infrastructure/docker/.env`, then edit it:
   - `OUALIMP_DOMAIN`: the public domain.
   - `POSTGRES_PASSWORD` and `APP_DB_PASSWORD`: two different long random values, e.g. `openssl rand -base64 32`. Keep them in the company password manager.
   - `OUALIMP_COMPANY_NAME`: printed on Receipts and Delivery Notes.
   - `BACKUP_DIR` (default `/var/backups/oualimp`) and `BACKUP_REMOTE`, e.g. `offsite:oualimp-backups`.
3. `chmod 600 infrastructure/docker/.env`
4. `$DC up -d --build --wait` builds and starts the stack. The one-shot `migrate` service applies the migrations as the database owner and exits (`$DC ps -a` shows it `Exited (0)`); the API starts after it.
5. `sh infrastructure/docker/smoke.sh https://<domain>` must print four `ok:` lines (API process, API reaching the database, web app, client routes).
6. Create the first Admin: `$DC exec api oualimp create-admin --username <name> --full-name "<Full Name>"`. It prompts for the password.
7. Install the backup jobs (section 5) and run one backup by hand.

## 3. Go-live checklist

Do these in order, the week before the first real day:

- [ ] **Reference data** (Admin, in the web app): Plants, Products and Admixtures, a Price List per Plant, role ceilings (Plafonds), and one account per employee with their Plants.
- [ ] **Export the old customer table** to CSV from Excel: "CSV UTF-8" or "CSV (séparateur : point-virgule)". The header row must contain `numero` (or `N°Client`), `solde` and `dette` (rename e.g. "Solde (DA)" to "Solde" first; a missing one is reported as `column_missing`). The columns it understands are `numero`, `nom`, `entreprise`, `telephone`, `nif`, `rc`, `solde` and `dette`. Accents, case and spacing don't matter; `dette max` and `solde min` are ignored (there is no Credit Limit: Debt only comes from an Admin Override, ADR 0004). A row with `entreprise` filled in is a business, otherwise an individual. The Opening Balance is `solde − dette`.
- [ ] **Dry run the import:**

  ```sh
  docker cp clients.csv "$($DC ps -q api)":/tmp/clients.csv
  $DC exec api oualimp import-customers /tmp/clients.csv --by <admin username>
  ```

  It prints `N to create, opening total …` and writes nothing, not even to the audit trail, so it doesn't hold up anyone using the application: run it as often as needed, during working hours too. Errors are listed as `line N: <code>`. The common ones:
  - `phone_invalid`: 9–15 digits.
  - `nif_invalid`: 15–20 digits.
  - `nif_taken`: the same NIF twice.
  - `amount_invalid`: an amount that isn't a positive number, e.g. `-5` or `abc`, or that is 1 000 000 000 000 or more.
  - `numero_duplicate`, `numero_required`; `numero_invalid`: an old number longer than 20 characters.
  - `line 1: column_duplicate <field>`: two headers mean the same column, e.g. `Nom` and `Nom/Prénom`. Delete or rename one.
  - `line 0: encoding_invalid`: the file is neither UTF-8 nor Windows (cp1252) text. Save it again from Excel as "CSV UTF-8".

  Line numbers are the file's own lines, as a text editor shows them (a cell typed with Alt+Enter spans several).

  Fix the CSV and run the dry run again until it reports no errors.
- [ ] **Import for real:** the same command with `--commit`, outside working hours: until it finishes, every action that writes to the audit trail (Overrides, Adjustments, cancellations, new Customers, …) waits for it. Running it again is harmless: Customers already imported are listed as `skipped` and nothing is posted twice.
- [ ] **Spot-check three Customers** in the web app against the old system: one in credit, one in debt, one at zero. Search by their old number ("N° ancien").
- [ ] **Paper booklets:** print, per Plant, pre-numbered Delivery Note booklets `BLP-<plant code>-000001`, `-000002`, … (six digits, no year). Give them to the commercial agents and keep them for outages (section 7).
- [ ] **Backups:** cron installed, one manual `backup.sh` run, one manual `restore-check.sh` run, and both succeeded (section 5).
- [ ] Note the audit head printed by `$DC exec api oualimp audit-verify` in the go-live log.

## 4. Updating to a new version

1. `sh infrastructure/ops/backup.sh`. Don't continue unless it prints `backup written`.
2. `git pull`, then set the build id again: `export GIT_SHA=$(git rev-parse --short HEAD)`. It is baked into the web build, so devices drop the dashboard they saved under the old version; a stale value would keep it.
3. `$DC up -d --build --wait`. The `migrate` service runs the new migrations before the API starts; if it fails, the API is not started and `$DC logs migrate` says why. If the API stays unhealthy, read `$DC logs api`: `/api/health` answers 503 `database_unavailable` (logged with its cause) while the API cannot reach the database, whereas `/api/health/live` only checks that the process answers.
4. `sh infrastructure/docker/smoke.sh https://<domain>`
5. If the new version is broken, `git checkout <previous tag or commit>` and repeat step 3. If a migration already ran and the old version refuses the database, restore the backup from step 1 (section 6).

### Upgrading to Plan 8 (fleet)

From this version a Delivered Withdrawal must name a registered Vehicle and Driver. Right after migration 0019 runs, every Delivered Withdrawal is refused (`vehicle_required`) until the registry is filled, and the registry cannot be filled before the migration. Collected Orders (the Customer's own truck, typed freely) are not affected. Commercial Agents cannot add trucks or drivers, only Managers and the Admin can.

1. Deploy outside working hours (steps 1 to 4 above).
2. Before the first load of the day, a Manager (for their own Plants) or the Admin enters, in this order: the **Lessors** (Flotte → Loueurs), the **Vehicles** (Flotte → Véhicules: every Mixer Truck, and every Pump, with plate, label, capacity for trucks, Ownership and home Plant), then the **Drivers** (Flotte → Chauffeurs, with their employer: employee or a Lessor).
3. Check: Flotte → Véhicules and Flotte → Chauffeurs list everything the Plants use; open a Delivered Order's new Withdrawal form and confirm the truck and driver pickers offer them.
4. If a truck or driver is missing, the Agent sees "Aucun résultat" in the picker and cannot create the Delivery Note (Managers and Admin get a "+ Nouveau" link in the picker to add it on the spot). Ask a Manager to register it; paper Delivery Notes (section 7) follow the same rule when entered afterwards.

### Upgrading to Order Payments at the cash desk (ADR 0004)

Migrations 0022 to 0028 move existing records to the new rules. Nothing has to be entered by hand:

- Orders and quantity increases that were _Awaiting confirmation_ become _Awaiting payment_ with nothing paid: the Caisse queue lists each one with its full total left to pay, oldest first. Internal Orders that waited for a Manager now wait in the same queue, to be confirmed with the Internal method of payment.
- Credit Limits and their role ceilings (Plafonds) are removed. Customer balances do not change; a negative balance stays as **Debt** on the Customer Account.
- Overrides that were granted but not used yet (often by a Manager) are expired: the dashboard lists them as _Expiré_. If such an Order still needs one, the Cashier asks an Admin again from the queue.
- Past Account Top-ups (called Deposits before this version), bank transfers included, stay in history; transfer is no longer offered for new ones.
- Receipts keep their numbers. Top-ups, Order Payments and Refunds share the `RC` series, which continues after the highest number already issued.

Check after step 4 above: the Caisse tab shows every Order that was waiting, and the three spot-checked Customers of section 3 show the same balance as before.

**Downgrade is not supported.** Going back below 0022 would drop Order Payments while their ledger entries stay (the ledger is append-only) and set every Credit Limit to 0, so the migration refuses it once an Order Payment exists. To go back, restore the backup taken in step 1 (section 6); anything recorded since is lost.

## 5. Backups

What runs:

| Job | When | What it does |
|---|---|---|
| `infrastructure/ops/backup.sh` | every night 01:30 | Records the audit head, dumps the database (`pg_dump -Fc`) to `$BACKUP_DIR/oualimp-<UTC time>.dump` next to its `.audit` file, deletes local files older than 30 days, then copies to `BACKUP_REMOTE` and deletes off-site files older than 30 days. |
| `infrastructure/ops/restore-check.sh` | 1st of the month 04:00 | Restores the newest dump into a throw-away database `oualimp_restore_check`, checks that the recorded audit event is in it, re-verifies the whole audit hash chain with `oualimp audit-verify` (run in the `api` container, so the stack must be up), prints row counts, then drops it. Production is never touched. |

Install them with `crontab -e` as a user allowed to run `docker`:

```cron
MAILTO=it@example.dz
30 1 * * * cd /opt/oualimp && sh infrastructure/ops/backup.sh
0 4 1 * * cd /opt/oualimp && sh infrastructure/ops/restore-check.sh
```

Exit statuses, which cron mails on output:
- `backup.sh`: 0 = ok; 1 = the dump failed and nothing was written; **2 = the dump is fine but the off-site copy was skipped or failed**. Fix `BACKUP_REMOTE` or rclone. Until then the backups exist only on this server.
- `restore-check.sh`: 0 = `restore check ok`; 1 = the backup can't be restored, its audit head doesn't match, or its hash chain is broken (`audit trail altered at event N`). Investigate at once: keep the file, and run `oualimp audit-verify`.

Monthly, after the restore check, run `$DC exec api oualimp audit-verify`. It must say `chain intact`, and its `head: #N …` must be at or after the head in the newest `.audit` file. A head that went backwards means recent audit events were removed.

## 6. Restoring after a disaster

Use this when the database is lost or corrupted. Data entered after the backup is lost: list it from paper Receipts and Delivery Notes and re-enter it.

1. Pick the dump, normally the newest: `ls -t /var/backups/oualimp/*.dump | head -1` (or your `BACKUP_DIR`). If the server itself is gone, install a new one (sections 1–2, stopping before `create-admin`). Then fetch the dump **and its `.audit` file** from off-site: run `rclone lsf offsite:oualimp-backups` to see the times, then `rclone copy offsite:oualimp-backups . --include 'oualimp-<time>.*'`.
2. Stop the application, keeping the database running: `$DC stop api caddy`
3. Replace the database with the dump:

   ```sh
   $DC exec -T db dropdb -U oualimp oualimp
   $DC exec -T db createdb -U oualimp oualimp
   $DC exec -T db pg_restore -U oualimp --exit-on-error -d oualimp < /path/to/oualimp-<time>.dump
   ```

4. `$DC up -d --wait`. The `migrate` service runs any newer migrations and resets the `oualimp_app` password, then the API starts.
5. `$DC exec api oualimp audit-verify` must say `chain intact`. Its head should be at or after the one in the dump's `.audit` file.
6. `sh infrastructure/docker/smoke.sh https://<domain>`, then log in and check a few recent Orders and balances.

## 7. Working through an outage (paper Delivery Notes)

When the system can't be reached at a Plant (no internet, or the server is down):

1. **Orders and payments wait.** No new Order, Deposit or Payment Confirmation is taken on paper: they move money and need the credit check.
2. **Loads of already-confirmed Orders can still leave**, on a paper Delivery Note from the booklet:
   - The Agent fills in the Order number, quantity, truck, driver and the customer's name, and keeps the carbon copy.
   - The Agent may only load what remains on the Order, as known before the outage. When in doubt, call the Manager.
   - The Gate Guard checks the paper note, writes the **exit date and time** on it and signs it. The truck leaves with the original.
3. **When the system is back**, the Agent (or the Manager) enters each paper note:
   1. Open the Order and choose **Saisir un BL papier**.
   2. Copy the printed number `BLP-<plant>-NNNNNN`, the quantity, truck, driver, and the exit date and time written by the guard.
   3. The note appears as **Papier** and counts as delivered at that time.
   - Notes are accepted for 30 days after the exit. The exit time is never filled in for you: copy it from the paper. It can't be earlier than the Order's confirmation (`exited_at_before_order`): check the date you typed.
   - **Refused because the load exceeds the remaining quantity** (`quantity_exceeds_remaining`): first request a quantity increase and have the Cashier confirm it, then enter the paper note.
   - **Already entered** (`paper_number_taken`): someone entered it before. Check the Order's list.
4. **Keep the paper copies** with the day's documents. Spoiled or unused sheets are simply never entered; write "ANNULÉ" across them and file them too.

## 8. Notifications push (Web Push to the Admins)

The Admin's installed app (iOS Home Screen or any browser) is notified when an Override or a Refund Decision is waiting (ADR 0005). Without keys, push is simply off: the app works as before and the API logs `push_off`.

**Generate the keys once**, with the stack up:

```sh
$DC exec api oualimp gen-vapid-keys
```

It prints two lines, `OUALIMP_VAPID_PUBLIC_KEY=…` and `OUALIMP_VAPID_PRIVATE_KEY=…`. Paste them into `infrastructure/docker/.env` with the other secrets, and add a contact so the push services can reach you: `OUALIMP_VAPID_SUBJECT=mailto:it@example.dz`. Keep the private key like a password (also in the password manager that holds the other secrets). Then `$DC up -d` to restart the `api` with the new values. Admins turn notifications on from the app itself (on iOS the app must first be added to the Home Screen).

**Rotating the keys invalidates every subscription.** A subscription is tied to the public key it was made with: with a new pair, the push services refuse every existing one with 401 or 403, not 404/410, so the API does not delete them by itself and they stay as dead rows (`push_failed` in the logs). After a rotation you **must** clear them, and each Admin must then turn notifications on again in the app:

```sh
$DC exec db psql -U oualimp -d oualimp -c "delete from push_subscription"
```

Do not rotate without a reason (a leaked private key). Changing only `OUALIMP_VAPID_SUBJECT` does not affect subscriptions.

**Firewall.** The server sends pushes itself, so it must reach the push services outbound on TCP 443: `*.push.apple.com` for iPhone and Safari, and if Admins use other browsers `fcm.googleapis.com` (Chrome, Edge, Android) and `*.push.services.mozilla.com` (Firefox). No inbound port is needed.

**Checking delivery** in the API logs (`$DC logs api | grep <event>`):

| Event | Meaning |
|---|---|
| `push_off` | No public or private key is set: nothing is sent. Check `.env` and restart the `api`. |
| `push_prepare_failed` | The notification could not be prepared (the Admin's subscriptions could not be read); that notification is not sent. The error type is in the line. |
| `push_dispatch_failed` | Sending to one device failed before reaching the push service. Look at `host` and `error` (DNS, firewall, timeout). |
| `push_failed` | The push service refused or could not be reached (`status`, or `error` for network errors). A status 401/403 usually means the keys do not match the subscription. |
| `push_subscription_gone` | The push service answered 404 or 410: the device unsubscribed or was reset, and its subscription was deleted. Normal; that Admin turns notifications on again. |
| `push_forget_failed` | A gone subscription could not be deleted; it is retried at the next push. |
| `push_not_sent` | The API was shutting down; the push was dropped. |

Logs name the push service's host, never the subscription address.

## 9. Pilot hosting (Render + Neon, free tier)

During the pilot, OualiMP does not run on a VPS: the API is a free Render web service, the web app a free Render static site (or Vercel Hobby, if the spike in the plan sent it there), PostgreSQL a free Neon project, all in Frankfurt. Why, and when to move to the VPS of sections 1–8: [ADR 0007](../adr/0007-pilot-hosting-on-free-managed-services.md). Setup steps: [the pilot deployment plan](../superpowers/plans/2026-12-02-pilot-deployment.md), tasks 8 and 9.

Sections 1–8 do not apply during the pilot except §3 (go-live checklist, done in the app) and §7 (paper Delivery Notes during an outage).

| What | Where |
|---|---|
| Web app (the address users install) | `https://oualimp.onrender.com` — never rename the static site service: installed apps and push subscriptions are tied to it |
| API | `https://oualimp-api.onrender.com`; the web app reaches it through its `/api/*` rewrite, but the address is public too |
| Database | Neon project `oualimp`, direct endpoint, role `oualimp` (owner, migrations only) and `oualimp_app` (the API) |
| Config | `render.yaml` in the repo; secret values in the Render dashboard and in GitHub → Environments → `pilot` |
| Deploy | GitHub Actions *deploy-pilot*, after CI passes on `Prod` |
| Backups | GitHub Actions *backup-pilot* (nightly) and *restore-check-pilot* (monthly), artifacts kept 30 days |
| Uptime | UptimeRobot monitor on `/api/health/live`, every 5 min |

**Updating.** Work merges into `main` as usual; a release is a pull request from `main` into `Prod`. When CI is green on `Prod`, *deploy-pilot* migrates Neon as the owner, then deploys the API, then the web app. A failed migration deploys nothing: read the job's log, fix on `main`, then release again. To redeploy, run *deploy-pilot* by hand (Actions → deploy-pilot → Run workflow), optionally with a commit SHA (default: the head of `Prod`); a commit older than the database's migrations fails at the migration step and deploys nothing. Both services are deployed at the commit that was migrated, not at whatever `Prod` points to by then. Render's auto-deploy is off on purpose: never turn it on, the API would start before its migration. The same steps run from a PC with `infrastructure/ops/deploy-pilot.sh` (settings listed at its top).

**Backups.** Each night *backup-pilot* stores `oualimp-<UTC time>` (dump + audit head, encrypted with `age`) as an artifact of its run. A red run means no backup that night. GitHub e-mails a scheduled run's failure only to the person who last changed its `cron` line: that person must be on call, or must forward those e-mails to IT. Each month *restore-check-pilot* restores the newest one into a throw-away database and runs `oualimp audit-verify`; red means investigate at once, as in §5. To check a backup by hand instead, from a PC with a local PostgreSQL 16 and `apps/api`'s virtualenv active: `BACKUP_AGE_KEY_FILE=key.txt PGHOST=localhost PGUSER=… PGPASSWORD=… sh infrastructure/ops/restore-check-pilot.sh oualimp-<stamp>.dump.age` (the `.audit.age` file next to it). GitHub turns scheduled workflows off after 60 days without activity in a public repository: if a month passes without a *backup-pilot* run, re-enable it (Actions → backup-pilot).

**Restoring.** Download the artifact from the *backup-pilot* run you want (Actions → backup-pilot → the run → Artifacts), decrypt with the `age` private key from the password manager (`age -d -i key.txt oualimp-….dump.age > oualimp.dump`), then restore into a **new** Neon database first and check it before switching. Create it in the Neon console (Databases → New, owner `oualimp`), then `pg_restore --exit-on-error -d "<owner URL of the new database>" oualimp.dump` — keeping owners and privileges, as in §6: both roles exist across the Neon project, so `oualimp_app` gets back exactly its grants (a `--no-privileges` restore would leave the API without access to any table). Run `oualimp audit-verify --database-url "postgresql+psycopg://oualimp:…@<Neon host>/<new database>?sslmode=require"` on it (from a PC, in `apps/api`), then point both sides at it — `NEON_DB_NAME` in the GitHub `pilot` environment and `OUALIMP_DB_NAME` on the Render API service — and run *deploy-pilot* by hand (it migrates the new database if needed, sets `oualimp_app`'s password, then redeploys). For an error found within Neon's free restore window (a few hours), Neon's own restore (console → Restore) is faster and loses less.

**GitHub settings** (Settings → Environments → `pilot`). Secrets: `NEON_HOST` (Neon's direct host), `NEON_OWNER_PASSWORD`, `APP_DB_PASSWORD` (the same value as `OUALIMP_DB_PASSWORD` on Render), `RENDER_API_DEPLOY_HOOK`, `RENDER_WEB_DEPLOY_HOOK`, `RENDER_API_KEY`, `RENDER_API_SERVICE_ID`, `BACKUP_AGE_KEY` (the `age` private key). Variables: `BACKUP_AGE_RECIPIENT` (the `age` public key, `age1…`), `NEON_DB_NAME` (optional, default `oualimp`).

**The backup key pair** must be a classic X25519 one: `age-keygen -pq=false -o key.txt`, then `age-keygen -y key.txt` prints the public key. Since `age` 1.3, `age-keygen` makes a post-quantum key (`age1pq1…`) unless told otherwise, and the `age` the workflows install from Ubuntu can't encrypt to it: every *backup-pilot* run would fail. Store `key.txt` in the password manager, then delete it.

**Login rate limit behind Render.** The API keys the login limit on the client address found in `X-Forwarded-For`, trusting only the proxies listed in `FORWARDED_ALLOW_IPS` (`render.yaml`: Render's internal `10.x`, Cloudflare's ranges, Render's rewrite proxy `74.220.48.0/24`). If Render ever changes its rewrite proxy's address, every user would share that one address's budget: logins start getting `429 rate_limited` for everyone at once. Then: compare `https://www.cloudflare.com/ips-v4` and `ips-v6` with the list, find the new proxy address (plan Task 1 describes the one-off echo route used to measure it), update `render.yaml`, and release. Until the release, the value can be edited on the Render API service (Environment) and the API redeployed.

**Cold starts.** A free Render service sleeps after about 15 minutes without a request; the UptimeRobot monitor stops that. If users report a first page taking up to a minute, check the monitor first (paused, or its e-mail alerts). Render can also restart a free instance at any time; requests in flight then fail once and the user retries.

**Limits to watch, monthly** (any of them is a trigger to move to the VPS, ADR 0007):
- Neon console → Storage: under 0.4 GB of the free 0.5 GB.
- Neon console → Compute hours used this month, against the free allowance.
- Render dashboard → Usage: instance hours under 750.

**Secrets.** Owner password: Neon + GitHub `pilot` environment only — never in Render. App password: Render + GitHub. VAPID keys: Render (rotation rules of §8 apply: delete the subscriptions with `psql "<owner URL>" -c "delete from push_subscription"`). `age` private key: password manager, and GitHub only if the monthly restore check runs there. Keep the list of GitHub repository admins short: each of them can read the owner password through a workflow.
