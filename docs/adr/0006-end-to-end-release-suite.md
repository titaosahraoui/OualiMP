# Releases are gated by an end-to-end suite run on the production stack

The API tests run each module against PostgreSQL, and the web tests render each page against a mocked API. Neither proves that the built web app, Caddy, the API and the database work together: a renamed field, a role check that disagrees with a page, or a service worker that never picks up a new build passes both. We add an **end-to-end suite** (`e2e/`) that drives the real thing, and run it before a release rather than on every change.

## Decisions

- **Playwright, one tool for API and UI.** `*.api.spec.ts` call the HTTP API through the typed `@oualimp/contracts` client; `*.ui.spec.ts` drive Chromium in French, with selectors taken from `fr.json` and roles/labels (no test ids).
- **The production build, not dev servers.** `e2e/stack.sh up` builds `compose.prod.yml` from the commit under test (Caddy on `https://localhost`, internal TLS), runs the smoke test, then `oualimp seed`. The stack is throwaway: its project name must end in `-e2e`, and `down` deletes its volumes.
- **Seeded staff log in once per run** (`auth.setup.ts`), so parallel specs never trip the 5-failure lockout. Specs make their own Customers and Orders through API factories, so they are independent and run in parallel. Where totals must be exact (the Cash Closing), the spec creates its own cashier.
- **Releases only.** `.github/workflows/e2e-release.yml` runs on a push to `prod`, a `v*` tag, or by hand; never on pull requests or `main`. It uploads the Playwright report, traces and the stack logs.
- **A known bug is pinned, not skipped.** A test of behaviour that is promised but broken is marked `test.fail` with the reason, so the suite stays green and flags the fix.

## Consequences

- A cross-layer bug merged to `main` is found at release time, not on its pull request. A release takes about 10 minutes more.
- Wording changes in `fr.json` that a spec relies on break the spec loudly, by design.
- Locally: `pnpm e2e:up`, `pnpm e2e`, `pnpm e2e:down` (Docker, ports 80/443 free).
