# The pilot runs on free managed services (Render + Neon); the VPS stays the target

Status: agreed 2026-12-02. Suspends the hosting part of [ADR 0001](0001-modular-monolith.md) ("on one VPS") for the pilot only; the modular monolith itself is unchanged. Plan: [docs/superpowers/plans/2026-12-02-pilot-deployment.md](../superpowers/plans/2026-12-02-pilot-deployment.md).

The company wants to use OualiMP for real (a pilot in production) before it pays for anything. A VPS costs money every month; Render and Neon have free plans that can run the same API, web build and PostgreSQL. So the pilot runs there, at no cost, and moves to the VPS of [ADR 0001](0001-modular-monolith.md) and `docs/ops/runbook.md` when one of the exit triggers below is hit.

## Decisions

- **Region: Frankfurt for everything.** Render Frankfurt for both services, Neon AWS `eu-central-1`. The API makes several database round trips per request, so it must sit next to the database; Frankfurt is the closest major region to Algeria.
- **API: a free Render web service** built from the existing `infrastructure/docker/api.Dockerfile`, connecting to Neon's **direct** endpoint (`sslmode=require`), not the pooler: psycopg 3 prepares statements after 5 executions, which PgBouncer in transaction mode can break, and one instance with SQLAlchemy's default pool is well inside Neon's connection limit.
- **Web: a free Render static site** serving the Vite build. A static site needs no running process: it is served from Render's CDN, and free static sites don't consume the 750 instance-hours of the free plan. **Vercel Hobby is the fallback** if Render's rewrite can't proxy the API correctly (step 1 of the plan checks this); the pilot is non-commercial, which Hobby's terms require.
- **One origin.** The browser talks only to the static site; a rewrite sends `/api/*` to the API service. The `SameSite=Strict` session cookie, the CSP `connect-src 'self'` and the relative `/api` client keep working unchanged. Because a rewriting proxy sends the API's own host upstream while the browser's `Origin` stays the site's, the origin check ([issue #91](https://github.com/titaosahraoui/OualiMP/issues/91)) gains an explicit allowlist, `OUALIMP_ALLOWED_ORIGINS`, instead of trusting a forwarded header.
- **No custom domain.** The app lives at its `*.onrender.com` (or `*.vercel.app`) address. That origin is named once and kept: installed apps and push subscriptions are tied to it.
- **ADR 0003 holds: Render never gets the owner password.** Migrations (`alembic upgrade head`, then `oualimp set-app-db-password`) run in a GitHub Actions deploy job, with the Neon owner credentials as GitHub secrets; only then does the job call the Render deploy hooks. It runs after CI passes on the `Prod` branch: `main` stays the integration branch, and a release is a merge of `main` into `Prod`. Render's auto-deploy is off. The API service gets `oualimp_app` only.
- **Configuration as code:** a `render.yaml` Blueprint declares both services, the rewrite, the response headers (security headers, Report-Only CSP, PWA cache rules: what Caddy does on the VPS) and the names of the environment variables; secret values are set in the dashboard. `tests/test_deploy_files.py` checks that no owner credential reaches the API service.
- **The static site has no region:** Render serves static sites from its CDN; "Frankfurt" applies to the API and Neon.
- **The 1 MB body cap moves into the API** (an ASGI middleware), since neither Render nor Vercel caps at 1 MB. Caddy keeps its own cap on the VPS.
- **No cold starts during work.** A free Render web service sleeps after about 15 minutes idle and takes 30–60 s to wake. A free UptimeRobot monitor requests `/api/health/live` every 5 minutes, day and night (744 h a month, under the 750 free hours). That endpoint doesn't touch the database, so Neon still suspends when idle and its free compute hours are spared.
- **Backups we own.** Neon's free plan keeps only a short restore window, so a nightly GitHub Actions job takes a `pg_dump -Fc` (as the owner, like the migrations: the application role cannot read `alembic_version`) and the audit head, encrypts both with `age` and keeps them as a workflow artifact for 30 days. A monthly job restores the newest one into a throw-away PostgreSQL container and runs `oualimp audit-verify` on it. The `age` private key is kept offline with the other secrets, and also as a GitHub secret so that monthly job can decrypt: accepted because GitHub already holds the owner password, so it gains no data it couldn't already read. Without it, the same script runs by hand from a PC.
- **First data from a PC.** The first Admin (`oualimp create-admin`) and the Customer + Opening Balance import (`oualimp import-customers`, dry run first) run once from a developer machine against Neon, with a temporary `.env` deleted afterwards.

## Consequences

- No monthly cost. Accounts on Render, Neon, UptimeRobot (and Vercel if the fallback is taken) belong to the company, not a person.
- **Storage limit: 0.5 GB** on Neon's free plan. Fine for the pilot's volume; watched monthly.
- **If the pinger stops**, the first request after an idle quarter hour waits up to a minute. Render may also restart a free instance at any time; requests in flight then fail and are retried by the user.
- **The origin is permanent.** Moving to a custom domain or to the VPS later means every user reinstalls the app and each Admin turns notifications on again, once.
- Backups depend on GitHub Actions and on the `age` key being kept safe. A lost key makes every backup unreadable; a leaked one (password manager or GitHub) makes them all readable.
- Deploy hooks name the exact commit that was migrated (`ref=`), so two merges in a row never ship code ahead of its migration.
- The owner password exists in two places: Neon and GitHub's secrets. Anyone with admin rights on the repository can use it in a workflow; keep that list short.
- No server to patch, and no host-level access for an attacker to reach the owner password (the known limit in ADR 0003 shrinks to "GitHub admin or Neon console").

## Exit triggers: move to the VPS (runbook sections 1–8) when any is true

- The database passes 0.4 GB, or Neon's free compute hours run out in a month.
- The pilot becomes regular commercial use, or terms of a free plan change against it.
- The company accepts a monthly budget for hosting.
- A restore is needed that the nightly dumps can't serve (an error found more than 30 days later, or a point-in-time recovery).

## Alternatives considered

- **Paid Render Starter + Neon Launch.** Always on, longer restore window, pre-deploy commands. Rejected for now: no budget. It is the natural step if the VPS isn't wanted later.
- **Vercel Hobby for the web.** Equivalent features; its terms allow personal, non-commercial use only. Kept as the fallback.
- **The browser calling Render directly (cross-origin).** Needs CORS with credentials, a `SameSite=None` cookie, a CSP change and an API base URL in the client; Safari's tracking prevention may block the cookie. Rejected.
- **Migrations as a Render pre-deploy command.** Not available on free instances, and it would put the owner password in the API service's environment, against ADR 0003.
- **Neon's pooled endpoint.** Not needed at one instance; risky with psycopg's prepared statements.
