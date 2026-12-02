# Pilot deployment (Render + Neon, free tier) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Tasks marked **(human)** are done by a person in a web dashboard; the agent prepares exact values and checks the result.

**Goal:** OualiMP running in production for a pilot at no cost: the web app as a Render static site, the API as a Render web service, PostgreSQL on Neon, all in Frankfurt, deployed and backed up from GitHub Actions.

**Architecture:** [ADR 0007](../../adr/0007-pilot-hosting-on-free-managed-services.md). One origin: the static site serves the SPA and rewrites `/api/*` to the API service. Migrations run from GitHub Actions as the owner; the API connects as `oualimp_app` (ADR 0003).

**Tech Stack:** FastAPI + SQLAlchemy + pytest (apps/api); Vite (apps/web); Render Blueprint (`render.yaml`); GitHub Actions; Neon PostgreSQL 16; `age` for backup encryption; UptimeRobot.

## Global Constraints

- **Region:** Render `frankfurt`, Neon `aws-eu-central-1`. Neon project on PostgreSQL **16** (same as CI and the VPS).
- **The owner password never reaches Render.** It is a GitHub secret used only by the deploy and backup workflows. `tests/test_deploy_files.py` enforces it on `render.yaml`.
- **Neon roles:** owner role `oualimp`, database `oualimp` owned by it (matching `migration_db_user` and `db_name` defaults). `oualimp_app` is created by migration 0006, as on the VPS.
- **Names are permanent:** the static site's service name decides the app's origin (`https://<name>.onrender.com`). Pick it once: **`oualimp`** (fallback `oualimp-erp` if taken). The API service: **`oualimp-api`**.
- **Nothing changes for the VPS setup:** every API change is opt-in by setting and keeps today's behaviour when unset; `compose.prod.yml` and the Caddyfile still pass their tests.
- **Free tier everywhere.** No step may need a paid feature (no Render pre-deploy command, no persistent disk, no Neon branching beyond the free allowance).

## Review Focus

1. **Login through the rewrite:** `Set-Cookie` from the API must reach the browser with `SameSite=Strict; Secure; HttpOnly` and the static site's host; the next request must carry it (Task 1, smoke in Task 10).
2. **Writes through the rewrite get past the origin check:** `Origin: https://oualimp.onrender.com` with `Host: oualimp-api.onrender.com` → allowed only because it's in `OUALIMP_ALLOWED_ORIGINS`; any other Origin still 403 (Task 2).
3. **Login rate limit keys on the real client IP**, not on a Render or rewrite proxy address, and a client can't choose its own key by sending `X-Forwarded-For` (Task 1 measures, Task 3 fixes if needed).
4. **Deploy order:** migrate succeeds → API deploys → static site deploys. A failed migration deploys nothing (Task 6).
5. **Backups are restorable and readable only with the offline key** (Task 7).

---

### Task 1: Spike — does Render's rewrite proxy the API correctly?

Throwaway, on Render free with a throwaway Neon database; nothing is merged except the findings written into this plan.

- [ ] Create a Neon free project (Frankfurt, PG 16) and a Render API service from `api.Dockerfile` by hand, env as in Task 5 (owner and app password can be the same throwaway value here; run `api-migrate.sh` once from a PC with the owner URL).
- [ ] Create a Render static site from `apps/web` with one rewrite `/api/*` → `https://<api>.onrender.com/api/*` and the SPA fallback `/*` → `/index.html`.
- [ ] Add a temporary debug route on a spike branch (never merged): `GET/POST /api/_spike` echoing `host`, `origin`, `x-forwarded-for`, `x-forwarded-host`, `x-forwarded-proto`, `scope["client"]`, body length and cookies.
- [ ] Check, through the **static site's** URL, and record each answer here:
  - [ ] `POST`, `PATCH`, `DELETE` with a JSON body reach the API with the body intact.
  - [ ] Login (`POST /api/auth/login`): `Set-Cookie` reaches the browser; the next `GET /api/auth/me` is authenticated.
  - [ ] Which `Host` the API sees (expected: the API's own host).
  - [ ] What `X-Forwarded-For` holds and what uvicorn puts in `scope["client"]` (the entrypoint runs `--proxy-headers --forwarded-allow-ips='*'`, which takes the left-most address — a client can forge it by sending its own `X-Forwarded-For`). Send a forged header and see whether it survives.
  - [ ] A 2 MB body: rejected or passed? A request held for 60 s: when does it time out?
  - [ ] Static site response headers set by rules apply to `/` and `/assets/*` but **not** overwrite the API's own headers on `/api/*`.
  - [ ] Migration 0006 ran on Neon (`create role oualimp_app nologin` and `alter default privileges`) and `set-app-db-password` worked as the Neon owner role.
- [ ] **Decision:** every check passes → Render static site. Any of the cookie / method / body checks fails → **web goes to Vercel Hobby**: replace the static-site part of Task 5 with a `apps/web/vercel.json` holding the same rewrites and headers (Vercel project root `apps/web`, region `fra1`, build `VITE_BUILD_ID=$VERCEL_GIT_COMMIT_SHA pnpm --filter web build`), and repeat the cookie and method checks there.
- [ ] Delete the spike services and Neon project.

### Task 2: API — explicit allowed origins for the origin check

**Files:** `apps/api/src/oualimp/config.py`, `apps/api/src/oualimp/origincheck.py`, `apps/api/src/oualimp/main.py`, `apps/api/tests/test_origin_check.py`

- [x] Test first: with `allowed_origins=["https://oualimp.onrender.com"]`, a `POST /api/...` with that Origin and `Host: oualimp-api.onrender.com` passes; `Origin: https://evil.example` → 403 `origin_forbidden`; `Origin: null` → 403; no Origin → passes (unchanged). With the setting empty, today's same-host rule still applies (existing tests unchanged).
- [x] `Settings.allowed_origins: list[str] = []` (env `OUALIMP_ALLOWED_ORIGINS`, JSON list as pydantic-settings reads it). Compare scheme + host + port exactly, case-insensitive, no trailing slash.
- [x] `OriginCheckMiddleware(app, allowed_origins=...)`: an Origin passes when it is same-host **or** listed.
- [x] Update the module docstring: why the list exists (a rewriting proxy changes `Host`).

### Task 3: API — trustworthy client IP for the login rate limit (only if Task 1 shows it's needed)

> **Task 1 findings (2026-12-02, on the real pilot, through a throwaway echo route deployed by SHA and removed):**
> - Through the web app: `X-Forwarded-For: <client's own entries>, CLIENT, CF, CF, 74.220.48.216 (Render's rewrite proxy), CF, 10.x`; direct to the API: `<client's own>, CLIENT, CF, 10.x`. `Host` is the API's own; `CF-Connecting-IP` is the rewrite proxy via the web app and can't be forged (Cloudflare answers 403).
> - With `--forwarded-allow-ips='*'` the key was the left-most entry: 11 forged logins in a minute all got 401 while the real IP was already limited (429). **Needed.**
> - Body, methods, cookies: a POST with a JSON body reaches the API through the rewrite (401 `invalid_credentials`), a 2 MB body gets 413 from the API, Origin `https://oualimp.onrender.com` passes and another gets 403. Migration 0006 created `oualimp_app` on Neon. Render static sites stay: no Vercel fallback.
> - Render deploys any commit by SHA (`render deploys create --commit`), even one not on `Prod`.

- [x] Done with uvicorn's own walk, no new code: `FORWARDED_ALLOW_IPS` in `render.yaml` lists Render's internal `10.0.0.0/8`, Cloudflare's published ranges and `74.220.48.0/24`; the entrypoint passes `${FORWARDED_ALLOW_IPS:-*}` (the VPS keeps `*`). uvicorn walks the header from the right and stops at the first untrusted address. Tested in `tests/test_client_ip.py` with the recorded headers, forged entries included (also entries that look like trusted proxies).

**Files:** `infrastructure/docker/api-entrypoint.sh`, possibly `apps/api/src/oualimp/ratelimit.py`, `apps/api/tests/test_rate_limit.py`

- [ ] If Task 1 showed the forged `X-Forwarded-For` value reaching `scope["client"]`: replace `--forwarded-allow-ips='*'` with an env-driven value (`${FORWARDED_ALLOW_IPS:-*}` keeps the VPS as is), or take the address added by the last trusted hop (right-most minus N hops, `OUALIMP_TRUSTED_PROXY_HOPS`). Pick whichever Task 1's header dump makes exact; test that a forged left-most entry doesn't change the rate-limit key.
- [ ] If Task 1 showed the real client IP and no way to forge it: write that finding into the plan and skip.

### Task 4: API — 1 MB request body cap

**Files:** `apps/api/src/oualimp/bodylimit.py` (new), `apps/api/src/oualimp/main.py`, `apps/api/src/oualimp/config.py`, `apps/api/tests/test_body_limit.py`

- [x] Test first: `POST /api/...` with `Content-Length: 1048577` → 413 `request_too_large` without calling the route; a chunked body passing 1 MB while streaming → 413; exactly 1 MB → reaches the route; `GET` untouched.
- [x] `Settings.max_body_bytes: int = 1_048_576`. Pure ASGI middleware: reject on `Content-Length` up front; otherwise wrap `receive` and count bytes, answering 413 once over.
- [x] Mounted outermost after the rate limit, so an oversize body costs nothing. Caddy's cap stays (defence in depth on the VPS).
- Done: `apps/api/src/oualimp/bodylimit.py`, inside the request-context middleware so refusals are logged with a request ID; French message `errors.request_too_large`.

### Task 5: Database settings for Neon + `render.yaml`

**Files:** `apps/api/src/oualimp/config.py`, `apps/api/tests/test_config.py`, `render.yaml` (new, repo root), `apps/api/tests/test_deploy_files.py`

- [x] `Settings.db_sslmode: str | None = None`; when set, passed as `query={"sslmode": ...}` in both URLs built from parts. Test: `require` appears in `database_url` and `migration_database_url`; unset → URLs unchanged.
- [x] `render.yaml`:
  - `oualimp-api`: `type: web`, `runtime: docker`, `dockerfilePath: ./infrastructure/docker/api.Dockerfile`, `dockerContext: .`, `plan: free`, `region: frankfurt`, `healthCheckPath: /api/health`, auto-deploy **off** (check the field name in Render's current Blueprint spec: `autoDeployTrigger: off` or `autoDeploy: false`). Env: `OUALIMP_DB_HOST`, `OUALIMP_DB_USER=oualimp_app`, `OUALIMP_DB_PASSWORD` (`sync: false`), `OUALIMP_DB_NAME=oualimp`, `OUALIMP_DB_SSLMODE=require`, `OUALIMP_COOKIE_SECURE=true`, `OUALIMP_API_DOCS=false`, `OUALIMP_ALLOWED_ORIGINS=["https://oualimp.onrender.com"]`, `OUALIMP_COMPANY_NAME`, rate limits, `OUALIMP_VAPID_*` (`sync: false`). Render injects `PORT`: make the entrypoint use `--port ${PORT:-8000}`.
  - `oualimp` (static): `runtime: static` (no `region`: static sites are served from Render's CDN), `buildCommand: corepack enable && pnpm install --frozen-lockfile && VITE_BUILD_ID=$RENDER_GIT_COMMIT pnpm --filter web build`, `staticPublishPath: apps/web/dist`, auto-deploy off.
  - Routes, in order: rewrite `/api/*` → `https://oualimp-api.onrender.com/api/*`; rewrite `/*` → `/index.html` (existing files win before rules, so `/assets/*`, `/sw.js` are served as files).
  - Headers, copied from the Caddyfile: on `/*` — `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Content-Security-Policy-Report-Only` (same value), `Permissions-Policy`, `Strict-Transport-Security`; `Cache-Control: no-cache` on `/sw.js`, `/manifest.webmanifest`, `/registerSW.js`; `Cache-Control: public, max-age=31536000, immutable` on `/assets/*`.
- [x] `test_deploy_files.py`: parse `render.yaml`; no `MIGRATION`/owner variable and no `POSTGRES_PASSWORD` on any service; `OUALIMP_DB_USER` is `oualimp_app`; the static headers' CSP equals the Caddyfile's (one source of truth checked by test); the API rewrite comes before the SPA fallback.

### Task 6: Deploy workflow

**Files:** `.github/workflows/deploy-pilot.yml` (new), `infrastructure/ops/deploy-pilot.sh` (new, so it can be run by hand too)

- [x] Trigger: `workflow_run` of `ci.yml` completed with `conclusion == 'success'` on `Prod` (changed from `main`: a release is a PR from `main` into `Prod`; CI also runs on pushes to `Prod`, and both Render services follow `Prod`), plus `workflow_dispatch` (default: `Prod`'s head). `concurrency: deploy-pilot` (no two deploys at once, never cancel one in progress). Environment `pilot` (secrets scoped to it, required reviewer optional).
- [x] Steps: checkout the CI-tested SHA → `uv sync --frozen --no-dev` in `apps/api` → with `OUALIMP_DB_HOST`, `OUALIMP_DB_SSLMODE=require`, `OUALIMP_DB_USER=oualimp_app`, `OUALIMP_DB_PASSWORD=${{ secrets.APP_DB_PASSWORD }}`, `OUALIMP_MIGRATION_DB_PASSWORD=${{ secrets.NEON_OWNER_PASSWORD }}`: run `infrastructure/docker/api-migrate.sh` → `curl -fsS -X POST "$RENDER_API_DEPLOY_HOOK"` → the hook answers with the deploy id: poll `GET https://api.render.com/v1/services/$RENDER_API_SERVICE_ID/deploys/<id>` (Render API key, free) until `status` is `live` (fail on `build_failed`/`update_failed`/`canceled`, or after 15 min) → check `https://oualimp.onrender.com/api/health` is 200 → `curl` the static site's deploy hook.
- [x] A failed migration stops the job before any hook is called. The job summary prints the deployed SHA and the migration head.
- [x] Database name from `vars.NEON_DB_NAME` (default `oualimp`) passed as `OUALIMP_DB_NAME`, so a restore into a new database (runbook §9) needs no code change.
- [x] Secrets: `NEON_HOST`, `NEON_OWNER_PASSWORD`, `APP_DB_PASSWORD`, `RENDER_API_DEPLOY_HOOK`, `RENDER_WEB_DEPLOY_HOOK`, `RENDER_API_KEY`, `RENDER_API_SERVICE_ID`. Never echo them; `set +x`.
- Done, plus: both deploy hooks get `&ref=<the migrated SHA>`, so a deploy never ships a later commit than the one it migrated (Render builds the branch head otherwise). Tested with fakes in `tests/test_pilot_ops_scripts.py`.

### Task 7: Backup and restore-check workflows

**Files:** `.github/workflows/backup-pilot.yml`, `.github/workflows/restore-check-pilot.yml` (new), `infrastructure/ops/backup-pilot.sh`, `infrastructure/ops/restore-check-pilot.sh` (new), `apps/api/tests/test_ops_scripts.py`

- [x] **Backup** (`schedule: '30 0 * * *'` = 01:30 Algiers, plus `workflow_dispatch`): install `postgresql-client-16` and `age`; read the audit head with `HEAD_SQL` from `infrastructure/ops/common.sh` (shared with `backup.sh`), then `pg_dump -Fc` as the owner; encrypt both with `age -r "$BACKUP_AGE_RECIPIENT"` (public key, a repository variable); upload as artifact `oualimp-<UTC stamp>` with `retention-days: 30`. Fail the job (GitHub emails) when the dump is empty.
- [x] **Restore check** (`schedule: '0 3 1 * *'`, plus `workflow_dispatch`): `services: postgres:16`; download the newest backup artifact (`gh run download` from the latest successful backup run); decrypt with `BACKUP_AGE_KEY` (secret — the only place the private key exists besides the password manager, see the note below); `pg_restore --no-owner --no-privileges --exit-on-error`; check the recorded audit head is present; run `oualimp audit-verify` against it; print row counts. Production is never touched.
- [x] Note in the runbook: putting the `age` private key in GitHub for the restore check means GitHub can read the backups. Accepted for the pilot because GitHub already holds the owner password; the alternative is running the restore check by hand monthly from a PC (`restore-check-pilot.sh <file>` works locally too).
- [x] Shell scripts tested like the existing ones (argument handling, exit codes with a fake `pg_dump`): `tests/test_pilot_ops_scripts.py`. The scripts connect with the libpq variables (`PGHOST`, `PGPASSWORD`, ...). The restore-check workflow creates `oualimp_app` in its throw-away container before restoring.

### Task 8: Accounts and secrets (human)

- [ ] **Neon** (company e-mail account): project `oualimp`, PG 16 (pick it explicitly: Neon defaults to a newer version, which the workflows' `pg_dump` 16 can't back up), region AWS Frankfurt. Rename/create role `oualimp` and database `oualimp` owned by it. Set the compute to suspend after 5 min (free default). Note the **direct** host (not `-pooler`).
- [ ] **Render** (company account, connected to the GitHub repo): *New → Blueprint* from `render.yaml`. Fill the `sync: false` values: `OUALIMP_DB_HOST` (Neon direct host), `OUALIMP_DB_PASSWORD` (= `APP_DB_PASSWORD`, `openssl rand -base64 32`), VAPID keys (`uv run oualimp gen-vapid-keys` on a PC), `OUALIMP_VAPID_SUBJECT`. Copy both deploy hook URLs.
- [ ] **GitHub** → Settings → Environments → `pilot`: the secrets of Task 6 and `BACKUP_AGE_KEY`; repository variable `BACKUP_AGE_RECIPIENT`. Generate the pair with `age-keygen -pq=false` on a PC (a post-quantum `age1pq1…` key, the default since age 1.3, can't be used by the apt `age` in the workflows; runbook §9); private key into the company password manager first.
- [ ] **UptimeRobot** (free): HTTP monitor `https://oualimp-api.onrender.com/api/health/live`, every 5 min, alert e-mail to IT. Also a keyword monitor on the static site for `/`.
- [ ] Record in the password manager: Neon owner + app passwords, `age` private key, VAPID private key, account logins.

### Task 9: First deploy and first data

> Unblocked once the Task 3 fix is released to `Prod` and redeployed.

- [ ] Run *deploy-pilot* by hand (`workflow_dispatch`). Check: migration head printed; `GET https://oualimp.onrender.com/api/health` 200; `/docs` 404.
- [ ] From a PC, with a temporary `apps/api/.env` (`OUALIMP_DB_HOST`, `OUALIMP_DB_SSLMODE=require`, `OUALIMP_DB_USER=oualimp_app`, `OUALIMP_DB_PASSWORD`): `uv run oualimp create-admin --username … --full-name …`; then `uv run oualimp import-customers <file.csv> --by <admin>` **without** `--commit`, read the report, then with `--commit`. Delete the `.env`.
- [ ] Admin creates Plants, Price Lists, users and role ceilings in the app (runbook §3 go-live checklist, unchanged).
- [ ] Run *backup-pilot* by hand once; then *restore-check-pilot* by hand once. Both green before users start.

### Task 10: Smoke test on real devices

- [ ] Desktop Chrome: log in, record an Account Top-up, print its Receipt, cancel it; check DevTools: no request leaves the static site's origin; session cookie `Secure; HttpOnly; SameSite=Strict`.
- [ ] Wait 20 min idle, then log in: no cold start (pinger works) — first request under 2 s (Neon wake ≈ 0.5 s is fine).
- [ ] iPhone (iOS ≥ 16.4): Add to Home Screen, log in as Admin, turn on notifications, have a Cashier request an Override → Notification arrives.
- [ ] CSP Report-Only: console shows no violation on the main paths (same rule as issue #92 before enforcing).
- [ ] Load a page after a new deploy: the build id changed and devices drop their saved dashboard (VITE_BUILD_ID set).

### Task 11: Docs

- [ ] Runbook §9 "Pilot hosting" (written with this plan) updated with Task 1's findings and the final URLs.
- [x] `docs/architecture/overview.md` §2: one paragraph + link to ADR 0007 under the diagram ("the pilot runs on Render + Neon").
- [ ] If the fallback was taken: ADR 0007 "Web" bullet updated to Vercel.
