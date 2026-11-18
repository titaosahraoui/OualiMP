# Plan 1 — Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A running OualiMP skeleton where an Admin logs in, manages Plants, users (roles + Plant access) and role ceilings, and every such change is audited — locally and in a production-like Docker stack.

**Architecture:** Modular monolith: one FastAPI app (`apps/api`) with modules under `oualimp.modules.*`, one PostgreSQL database, React SPA (`apps/web`) using types generated from the API's OpenAPI schema into `packages/contracts`. Caddy serves the SPA and proxies `/api`.

**Tech Stack:** Python 3.13 + uv, FastAPI, SQLAlchemy 2 (sync) + psycopg 3, Alembic, pydantic v2 + pydantic-settings, argon2-cffi, pytest + httpx; Node 22 + pnpm, Vite, React 18, TypeScript, Mantine 7, TanStack Query 5, React Router 6, i18next, openapi-typescript + openapi-fetch, Vitest + Testing Library + MSW; PostgreSQL 16, Docker Compose, Caddy 2.

**Spec:** `docs/architecture/overview.md` (+ `GLOSSARY.md`, `docs/adr/0001-modular-monolith.md`)

## Global Constraints

- All API routes are under `/api`. Errors return `{"detail": "<snake_case_code>"}`; no French text in the API.
- All UI text is French and comes from `apps/web/src/i18n/fr.json`; no hard-coded strings in components.
- Code and DB names use English glossary terms (Plant, Commercial Agent, Cashier, Gate Guard, Manager, Admin).
- Roles (exact values): `commercial_agent`, `cashier`, `gate_guard`, `manager`, `admin`. One role per user.
- Primary keys are UUIDv4; timestamps are `timestamptz` in UTC; money is `numeric(14,2)`.
- A module imports another module only via `oualimp.modules.<name>` (its `__init__`), never `oualimp.modules.<name>.<submodule>`.
- Session cookie `oualimp_session`: HttpOnly, SameSite=Strict, Secure when `COOKIE_SECURE=true`; idle timeout `SESSION_IDLE_MINUTES=30`; absolute lifetime 12 h.
- Login lock: 5 consecutive failures → username locked 15 min.
- Passwords: argon2id, minimum 8 characters.
- Plant `code`: `^[A-Z0-9]{1,6}$`, unique (used later in `BL-<PLANT>-…`).
- Lock files (`uv.lock`, `pnpm-lock.yaml`) are committed.

## Review Focus

1. A user disabled (or whose role/Plants change) while logged in → their existing sessions are revoked; next request gets 401. (Task 5)
2. Usernames differing only by case/whitespace (`" Ahmed"` vs `"ahmed"`) → normalised to lowercase-trimmed, duplicate rejected with 409 `username_taken`. (Task 4)
3. Disabling or demoting the last active Admin → 409 `last_admin`, so nobody can lock the company out. (Task 6)
4. Non-admin user created with zero Plants → 422 `plant_required`. (Task 6)
5. A session idle for exactly the timeout or a user hammering wrong passwords → 401 `session_expired` / 423 `account_locked`, never a 500. (Task 4)

---

## File Structure

```
pnpm-workspace.yaml, package.json, .gitignore, .editorconfig, README.md
infrastructure/docker/
  compose.dev.yml            # postgres only (db + test db)
  compose.prod.yml           # db, api, caddy
  api.Dockerfile, web.Dockerfile (build stage → caddy image), Caddyfile
  initdb/01-test-db.sql      # creates oualimp_test
apps/api/
  pyproject.toml, uv.lock, alembic.ini, alembic/{env.py, versions/}
  src/oualimp/
    main.py                  # create_app(): mounts routers, error handler
    config.py                # Settings
    db.py                    # engine, SessionLocal, Base, get_db
    export_openapi.py        # writes openapi.json to stdout
    cli.py                   # `create-admin`
    modules/identity/
      __init__.py            # public API (re-exports)
      models.py, passwords.py, sessions.py, service.py, deps.py, schemas.py, api_auth.py, api_admin.py
    modules/audit/
      __init__.py, models.py, service.py, api.py, schemas.py
  tests/
    conftest.py              # db + client fixtures
    test_health.py, test_architecture.py
    identity/…, audit/…
apps/web/
  package.json, vite.config.ts, tsconfig.json, index.html
  src/main.tsx, App.tsx, api/client.ts, i18n/{index.ts, fr.json}
  src/auth/{AuthProvider.tsx, RequireAuth.tsx, LoginPage.tsx}
  src/layout/AppShell.tsx
  src/admin/{PlantsPage.tsx, UsersPage.tsx, RoleCeilingsPage.tsx, AuditPage.tsx}
  src/test/{setup.ts, server.ts}
  src/**/*.test.tsx
packages/contracts/
  package.json (@oualimp/contracts), openapi.json, src/schema.d.ts, src/index.ts
```

---

### Task 1: Monorepo scaffold, dev database, health endpoint

**Files:**
- Create: root `pnpm-workspace.yaml` (`apps/web`, `packages/*`), `package.json` (scripts below), `.gitignore` (node_modules, .venv, dist, __pycache__, .env, .pytest_cache), `README.md` (dev setup commands from this task)
- Create: `infrastructure/docker/compose.dev.yml` — service `db`: `postgres:16`, port `5432:5432`, `POSTGRES_USER=oualimp`, `POSTGRES_PASSWORD=oualimp`, `POSTGRES_DB=oualimp`, volume `pgdata`, mounts `initdb/` to `/docker-entrypoint-initdb.d`
- Create: `infrastructure/docker/initdb/01-test-db.sql` — `CREATE DATABASE oualimp_test OWNER oualimp;`
- Create: `apps/api/pyproject.toml` (uv project `oualimp`, `requires-python = ">=3.13"`, src layout, dev deps pytest, httpx), `src/oualimp/{__init__.py, main.py, config.py}`
- Test: `apps/api/tests/test_health.py`

**Interfaces:**
- Produces: `oualimp.main.create_app() -> FastAPI`; `oualimp.config.Settings` with fields `database_url: str = "postgresql+psycopg://oualimp:oualimp@localhost:5432/oualimp"`, `test_database_url: str = "postgresql+psycopg://oualimp:oualimp@localhost:5432/oualimp_test"`, `session_idle_minutes: int = 30`, `cookie_secure: bool = False`; `get_settings() -> Settings` (lru_cached). Env prefix `OUALIMP_`.
- Root scripts: `"dev:db": "docker compose -f infrastructure/docker/compose.dev.yml up -d db"`, `"test:api": "cd apps/api && uv run pytest"`.

- [ ] **Step 1: Write the failing test**

```python
from fastapi.testclient import TestClient
from oualimp.main import create_app

def test_health_returns_ok():
    r = TestClient(create_app()).get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}
```

- [ ] **Step 2: Run it** — `cd apps/api && uv run pytest tests/test_health.py -v` → FAIL (`ModuleNotFoundError: oualimp.main`)
- [ ] **Step 3: Implement** `create_app()` with `GET /api/health`.
- [ ] **Step 4: Run it** → PASS. Also run `pnpm dev:db` then `docker compose -f infrastructure/docker/compose.dev.yml exec db psql -U oualimp -lqt` → lists `oualimp` and `oualimp_test`.
- [ ] **Step 5: Commit** — `git commit -m "chore: scaffold monorepo, dev postgres, api health endpoint"`

---

### Task 2: Database foundation, migrations, test fixtures, module-boundary test

**Files:**
- Create: `apps/api/src/oualimp/db.py`, `alembic.ini`, `alembic/env.py` (reads `get_settings().database_url`, target metadata `Base.metadata`)
- Create: `apps/api/tests/conftest.py`, `tests/test_db.py`, `tests/test_architecture.py`

**Interfaces:**
- Produces:
  - `oualimp.db.Base` (DeclarativeBase) with mixin `UUIDPk` (`id: Mapped[uuid.UUID]`, default `uuid4`) and `Timestamps` (`created_at` server default `now()`).
  - `oualimp.db.get_db() -> Iterator[Session]` FastAPI dependency.
  - Fixtures: `db` (a `Session` bound to a connection inside an outer transaction, rolled back after each test; uses `join_transaction_mode="create_savepoint"`), `client` (`TestClient` with `get_db` overridden to yield the same `db`). Schema created once per test session by running `alembic upgrade head` against `test_database_url` (drop/recreate `public` schema first).

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_db.py
from sqlalchemy import text

def test_db_fixture_connects_to_test_database(db):
    assert db.execute(text("select current_database()")).scalar() == "oualimp_test"

def test_alembic_version_table_exists(db):
    assert db.execute(text("select count(*) from alembic_version")).scalar() == 1
```

(Rollback isolation is proven from Task 3 on: tests that create the same `Plant(code="P1")` would otherwise conflict.)

```python
# tests/test_architecture.py
import ast, pathlib
ROOT = pathlib.Path(__file__).parents[1] / "src" / "oualimp" / "modules"

def test_modules_import_each_other_only_through_package():
    violations = []
    for f in ROOT.rglob("*.py"):
        own = f.relative_to(ROOT).parts[0]
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("oualimp.modules."):
                parts = node.module.split(".")
                if parts[2] != own and len(parts) > 3:
                    violations.append(f"{f}: {node.module}")
    assert violations == []
```

- [ ] **Step 2: Run** `uv run pytest tests/test_db.py tests/test_architecture.py -v` → `test_db_*` FAIL (fixture `db` not found); architecture test PASS (no modules yet).
- [ ] **Step 3: Implement** `db.py`, Alembic config (empty initial revision `0001_init`), `conftest.py` fixtures.
- [ ] **Step 4: Run** full suite → PASS. Run `uv run alembic upgrade head` against dev DB → exits 0.
- [ ] **Step 5: Commit** — `git commit -m "chore(api): sqlalchemy, alembic, transactional test fixtures, module boundary test"`

---

### Task 3: Identity models — Plants, users, roles, passwords, role ceilings

**Files:**
- Create: `modules/identity/{__init__.py, models.py, passwords.py}`, migration `0002_identity`
- Test: `tests/identity/test_models.py`, `tests/identity/test_passwords.py`

**Interfaces:**
- Produces (exported from `oualimp.modules.identity`):
  - `class Role(StrEnum)`: `COMMERCIAL_AGENT="commercial_agent"`, `CASHIER="cashier"`, `GATE_GUARD="gate_guard"`, `MANAGER="manager"`, `ADMIN="admin"`.
  - Models: `Plant(id, code: str unique, name: str, active: bool=True)`; `User(id, username: str unique, full_name: str, password_hash: str, role: Role, active: bool=True, failed_logins: int=0, locked_until: datetime|None, plants: list[Plant])` via table `user_plant`; `RoleCeiling(role: Role pk, credit_limit_max: Decimal|None, discount_max_pct: Decimal|None)`. Table names: `plant`, `app_user`, `user_plant`, `role_ceiling`.
  - Migration seeds one `role_ceiling` row per role: `admin` → both `NULL` (unlimited); all others → `0`.
  - `hash_password(raw: str) -> str`, `verify_password(raw: str, hashed: str) -> bool` (argon2-cffi `PasswordHasher`).
  - DB check constraint: `plant.code ~ '^[A-Z0-9]{1,6}$'`.

- [ ] **Step 1: Write the failing tests**

```python
def test_password_roundtrip():
    h = hash_password("s3cretpass")
    assert h.startswith("$argon2id$")
    assert verify_password("s3cretpass", h) and not verify_password("wrong", h)

def test_role_ceilings_seeded(db):
    rows = {r.role: r for r in db.scalars(select(RoleCeiling))}
    assert set(rows) == set(Role)
    assert rows[Role.ADMIN].credit_limit_max is None
    assert rows[Role.MANAGER].credit_limit_max == Decimal("0")

def test_plant_code_format_enforced(db):
    db.add(Plant(code="p-1", name="X")); 
    with pytest.raises(IntegrityError): db.flush()

def test_user_plants_relationship(db):
    p = Plant(code="P1", name="Centrale 1"); u = User(username="ali", full_name="Ali", password_hash="x", role=Role.CASHIER, plants=[p])
    db.add(u); db.flush()
    assert db.get(User, u.id).plants[0].code == "P1"
```

- [ ] **Step 2: Run** `uv run pytest tests/identity -v` → FAIL (import errors)
- [ ] **Step 3: Implement** models, passwords, migration with seed.
- [ ] **Step 4: Run** → PASS
- [ ] **Step 5: Commit** — `git commit -m "feat(identity): plants, users, roles, role ceilings, argon2 passwords"`

---

### Task 4: Sessions and auth API (login, logout, me, lockout, idle timeout)

**Files:**
- Create: `modules/identity/{sessions.py, service.py, deps.py, schemas.py, api_auth.py}`, migration `0003_sessions`; mount router in `main.py`; global handler so `HTTPException(detail=code)` returns `{"detail": code}`
- Test: `tests/identity/test_auth_api.py`

**Interfaces:**
- Produces:
  - Table `user_session(id, token_hash char(64) unique, user_id, created_at, last_seen_at, revoked_at)`; token = `secrets.token_urlsafe(32)`, stored as SHA-256 hex.
  - `normalize_username(raw: str) -> str` (strip + lower).
  - `@dataclass(frozen=True) CurrentUser(id: UUID, username: str, full_name: str, role: Role, plant_ids: frozenset[UUID])`.
  - Dependency `get_current_user(request, db) -> CurrentUser` — 401 `not_authenticated` (no/unknown cookie), 401 `session_expired` (idle ≥ `session_idle_minutes` or age ≥ 12 h or revoked, or user inactive); updates `last_seen_at`.
  - `revoke_user_sessions(db, user_id: UUID) -> None`.
  - Routes: `POST /api/auth/login` body `{username, password}` → 200 `MeOut` + cookie; 401 `invalid_credentials`; 423 `account_locked`. `POST /api/auth/logout` → 204 (revokes, clears cookie). `GET /api/auth/me` → `MeOut{id, username, full_name, role, plants: [{id, code, name}]}`.
  - Lockout: on failure `failed_logins += 1`; at 5 set `locked_until = now + 15 min` and reset counter; success resets counter. Unknown username → same 401 `invalid_credentials`.
  - Test helper (in `conftest.py`): `make_user(db, *, username="admin", password="password123", role=Role.ADMIN, plants=()) -> User` and `login(client, username, password="password123")`.

- [ ] **Step 1: Write the failing tests**

```python
def test_login_sets_cookie_and_me_returns_user(client, db):
    make_user(db, username="admin")
    r = client.post("/api/auth/login", json={"username": "  ADMIN ", "password": "password123"})
    assert r.status_code == 200 and "oualimp_session" in r.cookies
    assert client.get("/api/auth/me").json()["role"] == "admin"

def test_wrong_password_and_unknown_user_look_the_same(client, db):
    make_user(db, username="admin")
    a = client.post("/api/auth/login", json={"username": "admin", "password": "nope"})
    b = client.post("/api/auth/login", json={"username": "ghost", "password": "nope"})
    assert (a.status_code, a.json()) == (b.status_code, b.json()) == (401, {"detail": "invalid_credentials"})

def test_fifth_failure_locks_account_even_with_correct_password(client, db):
    make_user(db, username="admin")
    for _ in range(5): client.post("/api/auth/login", json={"username": "admin", "password": "bad"})
    r = client.post("/api/auth/login", json={"username": "admin", "password": "password123"})
    assert r.status_code == 423 and r.json() == {"detail": "account_locked"}

def test_idle_session_expires(client, db, freezer):   # pytest-freezer
    make_user(db); login(client, "admin")
    freezer.tick(timedelta(minutes=30))
    r = client.get("/api/auth/me")
    assert r.status_code == 401 and r.json() == {"detail": "session_expired"}

def test_activity_keeps_session_alive(client, db, freezer):
    make_user(db); login(client, "admin")
    freezer.tick(timedelta(minutes=29)); assert client.get("/api/auth/me").status_code == 200
    freezer.tick(timedelta(minutes=29)); assert client.get("/api/auth/me").status_code == 200

def test_logout_revokes(client, db):
    make_user(db); login(client, "admin")
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me").status_code == 401

def test_me_without_cookie(client):
    assert client.get("/api/auth/me").json() == {"detail": "not_authenticated"}
```

- [ ] **Step 2: Run** `uv run pytest tests/identity/test_auth_api.py -v` → FAIL (404s)
- [ ] **Step 3: Implement** sessions, service, deps, router (add `pytest-freezer` dev dep; compare times using DB `now()`-independent Python `datetime.now(UTC)` so the freezer controls it).
- [ ] **Step 4: Run** → PASS
- [ ] **Step 5: Commit** — `git commit -m "feat(identity): cookie sessions, login lockout, idle timeout"`

---

### Task 5: Authorization helpers and audit log

**Files:**
- Modify: `modules/identity/deps.py`, `modules/identity/__init__.py`
- Create: `modules/audit/{__init__.py, models.py, service.py, schemas.py, api.py}`, migration `0004_audit`
- Test: `tests/identity/test_authorization.py`, `tests/audit/test_audit.py`

**Interfaces:**
- Produces (identity): `require_roles(*roles: Role) -> Callable[..., CurrentUser]` (dependency; 403 `forbidden_role`; admin always passes); `ensure_plant_access(user: CurrentUser, plant_id: UUID) -> None` (403 `plant_forbidden`; admin always passes); `get_role_ceiling(db, role: Role) -> RoleCeiling`.
- Produces (audit): table `audit_event(id, at, actor_id uuid null, action text, entity_type text, entity_id uuid null, data jsonb)`; `record_event(db, *, actor_id: UUID | None, action: str, entity_type: str, entity_id: UUID | None, data: dict) -> None` (same transaction as caller, no commit); `GET /api/admin/audit?limit=50&before=<iso datetime>` admin-only, newest first, `limit` max 200.
- Action naming: `<entity>.<verb>` e.g. `user.created`, `user.disabled`, `plant.updated`, `role_ceiling.updated`.

- [ ] **Step 1: Write the failing tests**

```python
def test_require_roles_blocks_other_roles(client, db):
    # test-only route registered in the test via app.dependency on require_roles(Role.CASHIER)
    make_user(db, username="g", role=Role.GATE_GUARD, plants=[plant]); login(client, "g")
    assert client.get("/test/cashier-only").json() == {"detail": "forbidden_role"}

def test_admin_passes_plant_check_without_assignments():
    admin = CurrentUser(id=uuid4(), username="a", full_name="A", role=Role.ADMIN, plant_ids=frozenset())
    ensure_plant_access(admin, uuid4())  # must not raise

def test_plant_access_denied_for_unassigned_plant():
    u = CurrentUser(id=uuid4(), username="a", full_name="A", role=Role.CASHIER, plant_ids=frozenset({p1}))
    with pytest.raises(HTTPException) as e: ensure_plant_access(u, p2)
    assert e.value.status_code == 403 and e.value.detail == "plant_forbidden"

def test_record_event_and_list(client, db):
    admin = make_user(db); login(client, "admin")
    record_event(db, actor_id=admin.id, action="user.created", entity_type="user", entity_id=admin.id, data={"role": "admin"})
    items = client.get("/api/admin/audit").json()
    assert items[0]["action"] == "user.created" and items[0]["data"] == {"role": "admin"}

def test_audit_is_admin_only(client, db):
    make_user(db, username="m", role=Role.MANAGER, plants=[plant]); login(client, "m")
    assert client.get("/api/admin/audit").status_code == 403
```

- [ ] **Step 2: Run** `uv run pytest tests/identity/test_authorization.py tests/audit -v` → FAIL
- [ ] **Step 3: Implement** helpers, audit module, router mount.
- [ ] **Step 4: Run** full suite incl. `test_architecture.py` → PASS
- [ ] **Step 5: Commit** — `git commit -m "feat: role/plant authorization helpers and audit log"`

---

### Task 6: Admin API — Plants, users, role ceilings + `create-admin` CLI

**Files:**
- Create: `modules/identity/api_admin.py`, `src/oualimp/cli.py` (`[project.scripts] oualimp = "oualimp.cli:main"`)
- Modify: `modules/identity/{service.py, schemas.py}`
- Test: `tests/identity/test_admin_api.py`, `tests/test_cli.py`

**Interfaces:**
- Consumes: `require_roles`, `revoke_user_sessions`, `record_event`, `normalize_username`, `hash_password`.
- Produces (all admin-only):
  - `GET/POST /api/admin/plants`, `PATCH /api/admin/plants/{id}` (`name`, `active`; `code` immutable after creation). 409 `plant_code_taken`.
  - `GET/POST /api/admin/users`, `PATCH /api/admin/users/{id}` (`full_name`, `role`, `plant_ids`, `active`), `POST /api/admin/users/{id}/reset-password` (`{password}`) → 204. `UserOut{id, username, full_name, role, active, plants}` — never returns hash.
  - Errors: 409 `username_taken`, 422 `plant_required` (non-admin with no Plants), 422 `password_too_short` (<8), 409 `last_admin`.
  - Changing `role`, `plant_ids`, `active=false`, or resetting a password calls `revoke_user_sessions`.
  - `GET /api/admin/role-ceilings` → list of `{role, credit_limit_max, discount_max_pct}`; `PUT /api/admin/role-ceilings/{role}` → updates; `admin` row is read-only (422 `admin_ceiling_fixed`); `discount_max_pct` must be 0–100.
  - Every mutation records an audit event (`plant.created|updated`, `user.created|updated|password_reset`, `role_ceiling.updated`) with changed fields in `data` (never passwords).
  - CLI: `uv run oualimp create-admin --username U --full-name N` prompts for password (or `--password` for scripts); exits 1 with message if username exists.

- [ ] **Step 1: Write the failing tests**

```python
def test_create_user_normalizes_and_rejects_duplicate(admin_client, plant):
    body = {"username": " Ahmed ", "full_name": "Ahmed B", "password": "password123", "role": "cashier", "plant_ids": [str(plant.id)]}
    assert admin_client.post("/api/admin/users", json=body).json()["username"] == "ahmed"
    r = admin_client.post("/api/admin/users", json=body | {"username": "AHMED"})
    assert r.status_code == 409 and r.json() == {"detail": "username_taken"}

def test_non_admin_needs_a_plant(admin_client):
    r = admin_client.post("/api/admin/users", json={"username": "x", "full_name": "X", "password": "password123", "role": "cashier", "plant_ids": []})
    assert (r.status_code, r.json()) == (422, {"detail": "plant_required"})

def test_cannot_disable_or_demote_last_admin(admin_client, admin_user, plant):
    for patch in ({"active": False}, {"role": "manager", "plant_ids": [str(plant.id)]}):
        r = admin_client.patch(f"/api/admin/users/{admin_user.id}", json=patch)
        assert (r.status_code, r.json()) == (409, {"detail": "last_admin"})

def test_disabling_user_kills_their_session(admin_client, client2, cashier):
    login(client2, "cashier")
    admin_client.patch(f"/api/admin/users/{cashier.id}", json={"active": False})
    assert client2.get("/api/auth/me").status_code == 401

def test_role_ceiling_update_is_audited(admin_client):
    r = admin_client.put("/api/admin/role-ceilings/manager", json={"credit_limit_max": "500000.00", "discount_max_pct": "10"})
    assert r.status_code == 200
    ev = admin_client.get("/api/admin/audit").json()[0]
    assert ev["action"] == "role_ceiling.updated" and ev["data"]["credit_limit_max"] == "500000.00"

def test_admin_ceiling_is_fixed(admin_client):
    assert admin_client.put("/api/admin/role-ceilings/admin", json={"credit_limit_max": "1", "discount_max_pct": "1"}).json() == {"detail": "admin_ceiling_fixed"}

def test_plant_code_conflict(admin_client):
    admin_client.post("/api/admin/plants", json={"code": "P1", "name": "A"})
    assert admin_client.post("/api/admin/plants", json={"code": "P1", "name": "B"}).json() == {"detail": "plant_code_taken"}

def test_users_endpoint_is_admin_only(manager_client):
    assert manager_client.get("/api/admin/users").status_code == 403
```

(Add fixtures `plant`, `admin_user`, `admin_client`, `manager_client`, `client2` — a second `TestClient` on the same `db` — to `conftest.py`.)

- [ ] **Step 2: Run** `uv run pytest tests/identity/test_admin_api.py tests/test_cli.py -v` → FAIL
- [ ] **Step 3: Implement** service functions, router, CLI.
- [ ] **Step 4: Run** full suite → PASS
- [ ] **Step 5: Commit** — `git commit -m "feat(identity): admin API for plants, users, role ceilings; create-admin CLI"`

---

### Task 7: Contracts package and web shell with login

**Files:**
- Create: `apps/api/src/oualimp/export_openapi.py`; `packages/contracts/{package.json, src/index.ts}`; root script `"gen:contracts": "cd apps/api && uv run python -m oualimp.export_openapi > ../../packages/contracts/openapi.json && pnpm --filter @oualimp/contracts gen"`
- Create: `apps/web` Vite React-TS app; `src/{main.tsx, App.tsx, api/client.ts, i18n/{index.ts, fr.json}, auth/{AuthProvider.tsx, RequireAuth.tsx, LoginPage.tsx}, layout/AppShell.tsx, test/{setup.ts, server.ts}}`; `vite.config.ts` proxies `/api` → `http://localhost:8000`
- Test: `apps/web/src/auth/LoginPage.test.tsx`, `src/layout/AppShell.test.tsx`, `apps/api/tests/test_openapi_export.py`

**Interfaces:**
- Produces: `@oualimp/contracts` exports `paths` / `components` types and `createApiClient(baseUrl = "") ` (openapi-fetch, `credentials: "include"`).
- `useAuth(): { user: Me | null; loading: boolean; login(username, password): Promise<void>; logout(): Promise<void> }`.
- `<RequireAuth roles?: Role[]>` redirects to `/login` when no user, shows `t("errors.forbidden_role")` when role not allowed.
- Error display rule: `t(\`errors.${detail}\`)` with fallback `t("errors.unknown")`. `fr.json` contains at least: `errors.invalid_credentials` = "Nom d'utilisateur ou mot de passe incorrect", `errors.account_locked` = "Compte bloqué 15 minutes après 5 tentatives", `errors.session_expired` = "Session expirée, reconnectez-vous", `errors.forbidden_role`, `errors.unknown`, plus every API detail code from Tasks 4–6.
- AppShell nav by role: admin sees *Sites*, *Utilisateurs*, *Plafonds*, *Journal*; other roles see an empty home "Bienvenue" for now.
- On any 401 `session_expired` response, the client clears the user and navigates to `/login`.

- [ ] **Step 1: Write the failing tests**

```python
# apps/api/tests/test_openapi_export.py
def test_openapi_has_auth_and_admin_paths():
    spec = create_app().openapi()
    assert {"/api/auth/login", "/api/admin/users", "/api/admin/role-ceilings/{role}"} <= set(spec["paths"])
```

```tsx
// LoginPage.test.tsx (MSW handlers in src/test/server.ts)
it("shows French error on bad credentials", async () => {
  server.use(http.post("/api/auth/login", () => HttpResponse.json({ detail: "invalid_credentials" }, { status: 401 })));
  renderApp("/login");
  await user.type(screen.getByLabelText("Nom d'utilisateur"), "ali");
  await user.type(screen.getByLabelText("Mot de passe"), "bad");
  await user.click(screen.getByRole("button", { name: "Se connecter" }));
  expect(await screen.findByText("Nom d'utilisateur ou mot de passe incorrect")).toBeInTheDocument();
});

it("redirects to home after login", async () => { /* 200 MeOut admin → expect nav link "Utilisateurs" */ });

// AppShell.test.tsx
it("hides admin menu for a cashier", async () => {
  mockMe({ role: "cashier" }); renderApp("/");
  expect(await screen.findByText("Bienvenue")).toBeInTheDocument();
  expect(screen.queryByText("Utilisateurs")).toBeNull();
});
it("unauthenticated user is sent to /login", async () => { /* me → 401 not_authenticated → "Se connecter" button visible */ });
```

- [ ] **Step 2: Run** `pnpm --filter web test` and `uv run pytest tests/test_openapi_export.py` → FAIL
- [ ] **Step 3: Implement** export script, contracts package, web shell.
- [ ] **Step 4: Run** `pnpm gen:contracts && pnpm --filter web typecheck && pnpm --filter web test` → PASS; `git diff --exit-code packages/contracts` after a second `gen:contracts` → no diff.
- [ ] **Step 5: Commit** — `git commit -m "feat(web): contracts generation, login, role-aware app shell (fr)"`

---

### Task 8: Admin pages — Plants, users, role ceilings, audit

**Files:**
- Create: `apps/web/src/admin/{PlantsPage.tsx, UsersPage.tsx, RoleCeilingsPage.tsx, AuditPage.tsx}` + one `.test.tsx` each; routes in `App.tsx` under `<RequireAuth roles={["admin"]}>`

**Interfaces:**
- Consumes: admin endpoints from Task 6 via `createApiClient`, TanStack Query (`queryKey: ["admin", "users"]`, etc.; invalidate on mutation).
- Pages: table + create/edit modal (Mantine). Users form: username, full name, password (create only), role select (French labels: Agent commercial, Caissier, Agent de porte, Responsable, Administrateur), multi-select Plants (hidden/disabled when role = admin), active switch, "Réinitialiser le mot de passe" action. Ceilings: editable table, admin row read-only. Audit: newest-first list with "Charger plus" using `before`.
- Money displayed with `Intl.NumberFormat("fr-DZ", { style: "currency", currency: "DZD" })`.

- [ ] **Step 1: Write the failing tests**

```tsx
it("creating a user shows API conflict in French", async () => {
  server.use(http.post("/api/admin/users", () => HttpResponse.json({ detail: "username_taken" }, { status: 409 })));
  // fill form, submit → expect t("errors.username_taken") text
});
it("plant selector disappears when role is Administrateur", async () => { /* select role → plants field not in document */ });
it("admin ceiling row cannot be edited", async () => { /* row "Administrateur" shows "Illimité", no edit button */ });
it("audit page loads more with before=<last at>", async () => { /* assert MSW received ?before= of last item */ });
it("plants list shows code and name and allows deactivate", async () => { /* PATCH body {active:false} */ });
```

- [ ] **Step 2: Run** `pnpm --filter web test src/admin` → FAIL
- [ ] **Step 3: Implement** the four pages and routes.
- [ ] **Step 4: Run** `pnpm --filter web test && pnpm --filter web typecheck` → PASS
- [ ] **Step 5: Commit** — `git commit -m "feat(web): admin pages for plants, users, role ceilings, audit"`

---

### Task 9: Production-like Docker stack

**Files:**
- Create: `infrastructure/docker/{api.Dockerfile, web.Dockerfile, Caddyfile, compose.prod.yml, .env.example}`
- Modify: `README.md` (prod run section)

**Interfaces:**
- `api.Dockerfile`: python:3.13-slim + uv, `uv sync --frozen --no-dev`; entrypoint runs `alembic upgrade head` then `uvicorn oualimp.main:create_app --factory --host 0.0.0.0 --port 8000`.
- `web.Dockerfile`: node:22 build stage (`pnpm install --frozen-lockfile && pnpm --filter web build`) → `caddy:2` image with `dist` at `/srv`.
- `Caddyfile`: site `{$OUALIMP_DOMAIN}`; `handle /api/* { reverse_proxy api:8000 }`; `handle { root * /srv; try_files {path} /index.html; file_server }`.
- `compose.prod.yml`: `db` (postgres:16, volume, no published port), `api` (env from `.env`, `OUALIMP_COOKIE_SECURE=true`, depends_on db healthy), `caddy` (web image, ports 80/443, volumes `caddy_data`, `caddy_config`).
- `.env.example`: `OUALIMP_DOMAIN=localhost`, `POSTGRES_PASSWORD=change-me`, `OUALIMP_DATABASE_URL=postgresql+psycopg://oualimp:change-me@db:5432/oualimp`.

- [ ] **Step 1: Write the smoke check** — `infrastructure/docker/smoke.sh`: `curl -fsk https://localhost/api/health | grep '"ok"'` and `curl -fsk https://localhost/ | grep -i '<div id="root">'`.
- [ ] **Step 2: Run it before the stack exists** → FAIL (connection refused)
- [ ] **Step 3: Implement** Dockerfiles, Caddyfile, compose, env example.
- [ ] **Step 4: Run** `cp infrastructure/docker/.env.example infrastructure/docker/.env && docker compose -f infrastructure/docker/compose.prod.yml --env-file infrastructure/docker/.env up -d --build && sh infrastructure/docker/smoke.sh` → both checks pass; then `docker compose ... exec api oualimp create-admin --username admin --full-name Admin --password password123` and log in through `https://localhost` in a browser → admin menu visible.
- [ ] **Step 5: Commit** — `git commit -m "chore(infra): production docker stack with caddy, migrations on start, smoke test"`

---

## Done when

- `pnpm test:api`, `pnpm --filter web test`, `pnpm --filter web typecheck` all pass.
- `smoke.sh` passes against the prod stack and an Admin can create a Plant and a Cashier, the Cashier can log in and sees only "Bienvenue", and the audit page lists those actions.
- Next: write Plan 2 (Customers & cash desk) from `docs/architecture/overview.md` §8.
