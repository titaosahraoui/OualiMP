# Plan 5 — Go-live Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Put OualiMP into service for the employees. The Admin loads existing Customers with their Credit Limits and Opening Balances from the old system. Agents can enter pre-printed paper Delivery Notes after an outage. The database is backed up nightly off the VPS and restore-tested monthly. One runbook covers installing, updating, restoring and working through an outage.

**Architecture:** The import is a `customers` service, `import_customers`, driven by a new CLI command (`oualimp import-customers`). It reuses `create_customer` and `accounts.post_entry(kind=OPENING_BALANCE)`, and is all-or-nothing, with a dry run by default. Paper Delivery Notes are ordinary `Withdrawal`s created directly as `exited`, with `paper = true` and a pre-printed `BLP-<PLANT>-NNNNNN` number. They follow every existing rule: withdrawn and remaining quantity, status, Adjustments. Backups are two POSIX shell scripts run by the VPS's cron against the Compose `db` service. No new containers.

**Tech Stack:** unchanged from Plan 4. No new Python or web dependencies. On the VPS: `cron` and `rclone` (off-site copy).

**Spec:** `docs/architecture/overview.md` (§1 MVP "Import of Customers + Opening Balances", §6 Concrete flow "Paper Delivery Note fallback", §7 Backups and Connectivity, §8 row 5) + `GLOSSARY.md` (Opening Balance, Delivery Note, Withdrawal, Gate Exit) + `docs/adr/0002-customer-account-ledger.md` + `docs/superpowers/plans/2026-11-19-plan-4-withdrawals-gate.md` decision 7. The admin dashboard is **out of this plan**: it becomes Plan 6.

## Global Constraints

The Plans 1–4 Global Constraints still apply: `/api` prefix, `{"detail": "<code>"}` errors, French only in `fr.json`, UUIDv4 keys, `timestamptz` UTC, money as 2-decimal strings via `oualimp.money`, module imports only via `oualimp.modules.<name>`, services never commit, and the lock order cashier → order → withdrawal → account → counter → audit. In addition:

- Opening Balance = one `account_entry` of kind `opening_balance` per imported Customer, amount = `solde − dette` (positive = money the company holds, negative = Debt), label `ANC-<numero>`. No entry when the amount is 0 (DB check `amount <> 0`).
- The import is **all-or-nothing**: any row error means nothing is written. **Dry run is the default**; `--commit` writes.
- Paper Delivery Note number format (exact): `BLP-<PLANT CODE>-NNNNNN` (6 digits, no year), e.g. `BLP-P1-000123`. It is printed on the booklet, not allocated by `next_number`.
- A paper Withdrawal is created `exited`, never `created`. It is never cancellable (409 `already_exited`, as today), and it may receive Adjustments like any exited Withdrawal.
- Backups: `pg_dump -Fc` nightly, 30-day retention both locally and off-site, and a restore check monthly. Each dump is stored next to the audit head (`seq hash`) taken at the same time.
- New audit actions: `customers.imported` (one per import, with counts), `customer.imported` (one per Customer, with numero, credit limit and opening balance), `withdrawal.paper_entered`.

## Decisions this plan makes (not fixed by the spec — review before executing)

1. **The import runs from the CLI, not a web page.** It happens once at go-live, run by whoever installs the server, and it needs a dry run and a full report. CSV is what Excel saves ("CSV UTF-8" or "CSV (séparateur : point-virgule)"). No `.xlsx` reader is added.
2. **Columns** (header row required, matched case- and accent-insensitively, spaces and punctuation ignored):
   - `numero` (aliases `nclient`, `n client`): required, unique in the file.
   - `nom` (alias `nom prenom`).
   - `entreprise`.
   - `telephone` (alias `tel`).
   - `nif`.
   - `rc`.
   - `solde`, `dette`, `dette max` (alias `dettemax`): amounts ≥ 0, empty = 0.

   A row is a business when `entreprise` is non-empty, otherwise an individual. `dette max` becomes the Credit Limit. The old `solde min` column is **ignored**: OualiMP has no equivalent.
3. **The old customer number is kept** as `customer.legacy_number` (unique, nullable), shown on the Customer page and searchable. Staff know Customers by it. A rerun **skips** rows whose `numero` already exists and reports them, so a second run never posts a second Opening Balance.
4. **The CLI needs an acting Admin**, `--by <username>`. That user must be an active Admin, and the audit trail names them.
5. **Paper Delivery Notes are entered by the Commercial Agent or the Manager** of the Plant, from the Order page: the paper number, quantity, truck, driver, and the exit date and time written on the paper. `exited_at` must not be in the future and must be no older than **30 days**.
6. **No over-withdrawal from paper.** If the paper load is larger than the Order's remaining quantity, entry is refused (409 `quantity_exceeds_remaining`). The runbook says to have the increase confirmed first, then enter the note. Money never moves without a Payment Confirmation.
7. **Off-site target is any `rclone` remote** (`BACKUP_REMOTE`, e.g. `s3:bucket/oualimp` or an SFTP host). With `BACKUP_REMOTE` empty, the backup still dumps locally but exits with status 2, so cron's mail flags it.
8. **No booklet registry.** Paper numbers are checked only for format, Plant and uniqueness. Spoiled sheets are simply never entered.

## Review Focus

1. **Excel-flavoured CSV.** A `;`-separated file in cp1252 with a BOM-less header `N°Client;Nom/Prénom;Entreprise;Solde;Dette;Dette max` and amounts like `12 500,00` (no-break space, or a narrow no-break space in UTF-8 files) or `1.234,50` must parse. `12,5` is 12.50; `-5` or `abc` in an amount is a row error naming the line. (Task 1)
2. **All-or-nothing.** A file with 3 good rows and 1 bad phone writes nothing with `--commit`, reports the line, and exits 1. Rerunning a successful import creates nothing and posts nothing. (Tasks 1, 2)
3. **Opening Balance sign.** `solde 1000, dette 0` gives an entry of +1000.00. `solde 0, dette 2500` gives −2500.00, and the Customer page shows Debt 2 500,00. `solde 300, dette 300` gives no entry and a balance of 0. (Task 1)
4. **Paper number collisions.** The same `BLP-P1-000123` entered twice → 409 `paper_number_taken`. A `BLP-P2-…` number on a P1 Order → 422 `paper_number_invalid`. Lower-case or padded input is normalised. A scan of a paper number at the gate → 409 `already_exited`. (Task 3)
5. **Backup that silently fails.** If the `db` container is down, or `pg_dump` errors, `backup.sh` exits non-zero and leaves no truncated `.dump` behind. The restore check fails loudly if the restored audit head differs from the recorded one. (Task 5)

---

## File Structure

```
apps/api/
  alembic/versions/0017_customer_legacy_number.py   customer.legacy_number (unique, nullable)
  alembic/versions/0018_withdrawal_paper.py         withdrawal.paper boolean not null default false
  src/oualimp/modules/customers/importing.py        CSV parsing + import_customers service
  src/oualimp/modules/customers/{models,schemas,service,__init__}.py   legacy_number field, search, exports
  src/oualimp/modules/identity/{service,__init__}.py   acting_admin(db, username) -> CurrentUser
  src/oualimp/cli.py                                 import-customers command
  src/oualimp/modules/concrete/{models,schemas,withdrawals,api,__init__}.py   paper Withdrawals
  tests/customers/test_import.py, tests/test_cli.py, tests/concrete/test_paper_withdrawals.py
apps/web/src/
  orders/PaperWithdrawalModal.tsx (+ .test.tsx)     entry form
  orders/WithdrawalsCard.tsx                         button + "Papier" badge, no print for paper
  customers/…                                        show/search legacy number
  i18n/fr.json
infrastructure/
  ops/backup.sh, ops/restore-check.sh                cron scripts (POSIX sh)
  docker/.env.example                                BACKUP_DIR, BACKUP_REMOTE
  docker/walk-plan5.sh                               end-to-end walk of this plan
docs/ops/runbook.md                                  install, go-live, update, backup/restore, outage
```

---

### Task 1: Customer import service

**Files:**
- Create: `apps/api/alembic/versions/0017_customer_legacy_number.py`, `apps/api/src/oualimp/modules/customers/importing.py`, `apps/api/tests/customers/test_import.py`
- Modify: `customers/models.py` (`legacy_number: Mapped[str | None] = mapped_column(String(20), unique=True)`), `customers/schemas.py` (`CustomerOut.legacy_number: str | None`), `customers/service.py` (`search_customers` also matches `legacy_number`), `customers/__init__.py` (export the names below)

**Interfaces:**
- Consumes: `create_customer(db, CustomerIn, actor)`, `CustomerError(code)`, `accounts.post_entry(..., kind=EntryKind.OPENING_BALANCE, ...)`, `audit.record_event`.
- Produces:
  - `parse_customer_csv(raw: bytes) -> ParsedFile`: `ParsedFile(rows: list[ImportRow], errors: list[RowError])`.
  - `ImportRow(line: int, legacy_number: str, kind: CustomerKind, name: str | None, company_name: str | None, phone: str | None, nif: str | None, rc: str | None, credit_limit: Decimal, opening_balance: Decimal)`.
  - `RowError(line: int, code: str, detail: str = "")`.
  - `import_customers(db, rows: list[ImportRow], actor: CurrentUser) -> ImportReport`: `ImportReport(created: int, skipped: list[str], opening_total: Decimal, errors: list[RowError])`.
  - Frozen dataclasses. Line numbers are 1-based file lines (header = 1).

- [ ] **Step 1: Write the failing tests** in `tests/customers/test_import.py`. Add an `admin_user` fixture there: create the user with `make_user(db, username="importer", role=Role.ADMIN)` and return `CurrentUser(id=u.id, username=u.username, full_name=u.full_name, role=Role.ADMIN, plant_ids=frozenset())`.

```python
CSV = "N°Client;Nom/Prénom;Entreprise;Téléphone;Solde;Dette;Dette max\n" \
      "C001;;Sarl Atlas;0550 12 34 56;12 500,00;0;50 000\n" \
      "C002;Amine B.;;;0;2500;0\n" \
      "C003;Nadia K.;;;300;300;\n"

def test_parse_excel_semicolon_cp1252():
    p = parse_customer_csv(CSV.encode("cp1252"))
    assert p.errors == []
    a, b, c = p.rows
    assert (a.kind, a.company_name, a.phone, a.credit_limit, a.opening_balance) == (
        CustomerKind.BUSINESS, "Sarl Atlas", "0550 12 34 56", Decimal("50000.00"), Decimal("12500.00"))
    assert (b.kind, b.name, b.opening_balance) == (CustomerKind.INDIVIDUAL, "Amine B.", Decimal("-2500.00"))
    assert c.opening_balance == Decimal("0.00") and c.credit_limit == Decimal("0.00")

def test_parse_utf8_bom_and_commas():     # same rows as UTF-8 with BOM, ","-separated, "12 500.00" (narrow nbsp) -> 12500.00
def test_parse_amount_formats():          # "12,5" -> 12.50 ; "1.234,50" -> 1234.50 ; "1,234.50" -> 1234.50
def test_parse_row_errors_name_lines():   # "-5" -> RowError(line, "amount_invalid"); "abc" same; duplicate numero -> "numero_duplicate"; empty numero -> "numero_required"; missing header column numero -> RowError(1, "column_missing", "numero")
def test_import_creates_customers_and_opening_balances(db, admin_user):
    report = import_customers(db, parse_customer_csv(CSV.encode()).rows, admin_user)
    assert (report.created, report.skipped, report.errors, report.opening_total) == (3, [], [], Decimal("10000.00"))
    atlas = db.scalar(select(Customer).where(Customer.legacy_number == "C001"))
    assert atlas.credit_limit == Decimal("50000.00") and balance(db, atlas.id) == Decimal("12500.00")
    # C002 has one opening_balance entry of -2500.00 labelled "ANC-C002"; C003 has no entry
def test_import_is_rerunnable(db, admin_user):     # second run: created 0, skipped ["C001","C002","C003"], no new entries
def test_import_reports_invalid_rows(db, admin_user):   # bad phone on one row -> errors == [RowError(line, "phone_invalid")], other rows still counted; caller decides to roll back
def test_import_audits(db, admin_user):            # one "customers.imported" {created: 3, skipped: 0, opening_total: "10000.00"}; three "customer.imported" events
def test_search_matches_legacy_number(...):        # GET /api/customers?q=C00 returns the imported ones; CustomerOut has legacy_number
```

- [ ] **Step 2: Run them to verify they fail**

Run: `cd apps/api && uv run pytest tests/customers/test_import.py -q`
Expected: FAIL (`ImportError: parse_customer_csv`)

- [ ] **Step 3: Migration `0017`** (revises `0016`): add a nullable `customer.legacy_number varchar(20)` with a unique index `customer_legacy_number_key`.

- [ ] **Step 4: Implement `importing.py`**
  - **Decoding:** try `utf-8-sig`, fall back to `cp1252`. Pick the delimiter from the header line: `;` if it contains one, otherwise `,`.
  - **Headers:** normalise by NFKD-stripping accents, lower-casing, and removing everything that isn't `a-z0-9`. Then map through the aliases in Decision 2.
  - **Amounts:** remove spaces of every kind (`\s`, U+00A0, U+202F). If both `.` and `,` are present, the last one is the decimal separator and the other is dropped. A lone `,` is the decimal separator. Require `^\d+(\.\d{1,2})?$`, then quantise to cents.
  - **`import_customers`:** for each row, skip it when its `legacy_number` already exists. Otherwise, inside `db.begin_nested()`:
    1. `create_customer` with a `CustomerIn` built from the row. A `CustomerError` becomes `RowError(line, e.code)`.
    2. Set `legacy_number` and `credit_limit`.
    3. `post_entry` the Opening Balance when it isn't zero.
    4. Record `customer.imported`.

    Finish with one `customers.imported` event.

- [ ] **Step 5: Run the tests to verify they pass**, then the whole suite: `uv run pytest -q` → all pass.

- [ ] **Step 6: Commit** `feat(api): customer + opening balance import service`

### Task 2: `oualimp import-customers` CLI and legacy number in the web

**Files:**
- Modify: `apps/api/src/oualimp/cli.py`, `identity/service.py` + `identity/__init__.py`, `apps/api/tests/test_cli.py`, the web Customer page and list (show "N° ancien" when set), `fr.json`, the regenerated `packages/contracts`

**Interfaces:**
- Consumes: Task 1's `parse_customer_csv`, `import_customers`, `ImportReport`.
- Produces:
  - `identity.acting_admin(db, username: str) -> CurrentUser`. Raises `IdentityError("admin_not_found")` unless the user exists, is active and is an Admin.
  - CLI: `oualimp import-customers FILE --by USERNAME [--commit]`. Exit codes: 0 = ok, 1 = row errors or a bad `--by`, 2 = unreadable file.

- [ ] **Step 1: Failing tests** in `tests/test_cli.py`, using the existing `run(db, ...)` helper:

```python
def test_import_dry_run_writes_nothing(db, tmp_path, capsys):   # exit 0; stdout has "3 to create", "opening total 10000.00", "dry run: nothing written"; no Customer rows
def test_import_commit(db, tmp_path, capsys):                   # --commit -> exit 0, "3 created"; Customers exist
def test_import_rolls_back_on_any_error(db, tmp_path, capsys):  # one bad phone + --commit -> exit 1; stderr "line 3: phone_invalid"; no Customer rows
def test_import_requires_active_admin(db, tmp_path, capsys):    # --by an agent -> exit 1, "error: --by must name an active Admin"
```

- [ ] **Step 2: Run them to verify they fail.** `uv run pytest tests/test_cli.py -q` → FAIL (unknown command)

- [ ] **Step 3: Implement.**
  - Errors are printed one per line to stderr as `line N: <code> <detail>`.
  - The summary goes to stdout: counts, skipped numbers, and the opening total.
  - Commit only when `--commit` and there are no errors. Otherwise `db.rollback()`.
  - Web: show `legacy_number` under the name on the Customer page and in the search results, labelled `customers.legacyNumber` = "N° ancien".
  - Regenerate contracts with `pnpm gen:contracts`.

- [ ] **Step 4: Verify.** Run `uv run pytest -q` and `pnpm --filter web typecheck && pnpm --filter web test` → all pass.

- [ ] **Step 5: Commit** `feat: import-customers CLI, legacy number on customers`

### Task 3: Paper Delivery Notes (API)

**Files:**
- Create: `apps/api/alembic/versions/0018_withdrawal_paper.py`, `apps/api/tests/concrete/test_paper_withdrawals.py`
- Modify: `concrete/models.py` (`paper: Mapped[bool] = mapped_column(default=False, server_default=text("false"))`), `concrete/schemas.py` (`PaperWithdrawalIn`, `WithdrawalOut.paper: bool`), `concrete/withdrawals.py`, `concrete/api.py` (route + `STATUS` codes), `concrete/__init__.py`

**Interfaces:**
- Consumes: `lock_order`, `withdrawn_m3`, `refresh_status`, `record_event`, `now_utc`.
- Produces:
  - `create_paper_withdrawal(db, order_id, *, paper_number: str, quantity_m3: Decimal, truck: str, driver: str, exited_at: datetime, actor: CurrentUser) -> Withdrawal`.
  - `POST /api/orders/{id}/paper-withdrawals` (Agent, Manager; Plant access) returns 201 `WithdrawalOut`.
  - `PaperWithdrawalIn { paper_number: str (1..28), quantity_m3: Quantity, truck, driver (as WithdrawalIn), exited_at: AwareDatetime }`.
  - New error codes:
    - `paper_number_invalid` (422)
    - `paper_number_taken` (409)
    - `exited_at_in_future` (422)
    - `exited_at_too_old` (422)

- [ ] **Step 1: Failing tests:**

```python
def test_paper_withdrawal_is_exited_and_counts(agent_client, cashier_client, db, customer, freezer):
    freezer.move_to("2026-11-20T10:00:00Z")
    o = confirmed_order(agent_client, cashier_client, db, customer)                      # 2.00 m³ at P1
    r = agent_client.post(f"/api/orders/{o['id']}/paper-withdrawals", json={
        "paper_number": " blp-p1-000123 ", "quantity_m3": "2.00", "truck": "t1", "driver": "D1",
        "exited_at": "2026-11-19T15:30:00+01:00"})
    assert r.status_code == 201, r.text
    w = r.json()
    assert (w["number"], w["status"], w["paper"]) == ("BLP-P1-000123", "exited", True)
    assert datetime.fromisoformat(w["exited_at"]) == datetime(2026, 11, 19, 14, 30, tzinfo=UTC)
    assert agent_client.get(f"/api/orders/{o['id']}").json()["status"] == "completed"
    # last audit event: withdrawal.paper_entered {number, order_number, quantity_m3: "2.00", exited_at}

def test_paper_number_rules(...):       # duplicate -> 409 paper_number_taken; "BLP-P2-000001" on a P1 order -> 422 paper_number_invalid; "BLP-P1-123" -> 422
def test_paper_exit_time_window(...):   # now+1 min -> 422 exited_at_in_future; now-31 days -> 422 exited_at_too_old; now-30 days -> 201
def test_paper_respects_remaining_and_status(...):   # 2.01 on a 2.00 order -> 409 quantity_exceeds_remaining; awaiting_confirmation order -> 409 order_not_withdrawable
def test_paper_withdrawal_rules_downstream(...):     # cancel -> 409 already_exited; gate scan of its number -> 409 already_exited; adjustment returning 0.50 -> 201
def test_paper_roles(...):              # cashier, gate guard -> 403; agent of another Plant -> 403 plant_forbidden
```

- [ ] **Step 2: Run them to verify they fail** → FAIL (404 route)

- [ ] **Step 3: Migration `0018`** (revises `0017`): `withdrawal.paper boolean not null default false`.

- [ ] **Step 4: Implement `create_paper_withdrawal`.**
  1. Normalise the number (`strip().upper()`). Lock the Order.
  2. Check the status (`open | in_progress`).
  3. The number must match `^BLP-{re.escape(order.plant.code)}-\d{6}$`, and it must be unused (check before insert, and catch the unique-index `IntegrityError` inside `begin_nested`).
  4. The exit time window, against `now_utc()`.
  5. Quantity ≤ remaining.
  6. Insert with `status=EXITED`, `paper=True`, `created_*` and `exited_*` = actor, `exited_at` as given. Then `refresh_status` and audit.

- [ ] **Step 5: Run the tests to verify they pass**, then the full suite.

- [ ] **Step 6: Commit** `feat(api): paper delivery notes entered after an outage`

### Task 4: Paper Delivery Notes (web)

**Files:**
- Create: `apps/web/src/orders/PaperWithdrawalModal.tsx`, `PaperWithdrawalModal.test.tsx`
- Modify: `orders/WithdrawalsCard.tsx` (+ test), `orders/queries.ts` (`useCreatePaperWithdrawal(orderId)`), `i18n/fr.json`, `packages/contracts` (regenerated)

**Interfaces:**
- Consumes: Task 3's route and `WithdrawalOut.paper`.
- Produces: the `PaperWithdrawalModal({ orderId, opened, onClose })` component.

- [ ] **Step 1: Failing tests:**
  - The modal submits `{paper_number, quantity_m3, truck, driver, exited_at}`. `exited_at` is built from the date and time inputs as Africa/Algiers local time and sent as ISO with an offset.
  - It shows the French message for `paper_number_taken`.
  - `WithdrawalsCard` shows a "Papier" badge and no "Imprimer le BL" button for paper rows.
  - The "Saisir un BL papier" button is visible to agent and manager, and hidden for cashier.

- [ ] **Step 2: Run them to verify they fail.** `pnpm --filter web test -- PaperWithdrawal WithdrawalsCard` → FAIL

- [ ] **Step 3: Implement**, following `WithdrawalForm.tsx`. French strings:
  - "Saisir un BL papier"
  - "N° du BL papier"
  - "Date et heure de sortie"
  - "Papier"
  - The four new error codes:
    - `paper_number_invalid`: "Numéro invalide (format BLP-<centrale>-000000)"
    - `paper_number_taken`: "Ce BL papier est déjà saisi"
    - `exited_at_in_future`: "La sortie ne peut pas être dans le futur"
    - `exited_at_too_old`: "Sortie trop ancienne (plus de 30 jours)"

- [ ] **Step 4: Verify.** Run `pnpm --filter web typecheck && pnpm --filter web test` → all pass.

- [ ] **Step 5: Commit** `feat(web): enter paper delivery notes`

### Task 5: Nightly backup and monthly restore check

**Files:**
- Create: `infrastructure/ops/backup.sh`, `infrastructure/ops/restore-check.sh`
- Modify: `infrastructure/docker/.env.example` (`BACKUP_DIR=/var/backups/oualimp`, `BACKUP_REMOTE=`)

**Interfaces:**
- Consumes: the Compose `db` service (user `oualimp`, database `oualimp`) and the `audit_event(seq, hash)` columns.
- Produces:
  - `backup.sh`: writes `$BACKUP_DIR/oualimp-YYYYmmdd-HHMMSS.dump` and `.audit` (one line `seq hash`), deletes local files older than 30 days, then runs `rclone copy` to `$BACKUP_REMOTE` and `rclone delete --min-age 30d` there. Exit codes: 0 = ok, 1 = dump failed, 2 = off-site skipped or failed.
  - `restore-check.sh [dump]` (default: newest): restores into the throw-away database `oualimp_restore_check`, compares its audit head with the `.audit` file, and prints row counts of `customer`, `account_entry`, `concrete_order`, `withdrawal`. Prints `restore check ok` and exits 0; otherwise exits 1. It always drops the database.
  - Both read `COMPOSE_FILE` (default `infrastructure/docker/compose.prod.yml`) and `ENV_FILE` (default `infrastructure/docker/.env`).

- [ ] **Step 1: Implement `backup.sh`** (`set -eu`). Dump to `*.dump.partial` with `docker compose exec -T db pg_dump -U oualimp -Fc oualimp`, then `mv` it on success, so a failure never leaves a `.dump`. Take the audit head with `psql -At -c "select seq || ' ' || hash from audit_event order by seq desc limit 1"`.

- [ ] **Step 2: Implement `restore-check.sh`.** Use `dropdb --if-exists`, `createdb`, `pg_restore --no-owner --no-privileges -d oualimp_restore_check` (input piped through `exec -T`), then the head query and counts. Use `trap` to drop the database on exit.

- [ ] **Step 3: Verify against the dev database**, run from the repo root with `pnpm dev:db` up:

```sh
export COMPOSE_FILE=infrastructure/docker/compose.dev.yml BACKUP_DIR=$(mktemp -d) BACKUP_REMOTE=
sh infrastructure/ops/backup.sh; echo "exit $?"          # expect: dump + .audit written, "off-site copy skipped", exit 2
sh infrastructure/ops/restore-check.sh; echo "exit $?"   # expect: counts, "restore check ok", exit 0
echo "1 deadbeef" > "$(ls -t $BACKUP_DIR/*.audit | head -1)"; sh infrastructure/ops/restore-check.sh; echo "exit $?"   # expect: "audit head mismatch", exit 1
docker compose -f $COMPOSE_FILE stop db; sh infrastructure/ops/backup.sh; echo "exit $?"; ls $BACKUP_DIR   # expect: exit 1, no new .dump; then `pnpm dev:db`
```

- [ ] **Step 4: Commit** `feat(ops): nightly backup and restore check scripts`

### Task 6: Runbook, docs and the end-to-end walk

**Files:**
- Create: `docs/ops/runbook.md`, `infrastructure/docker/walk-plan5.sh`
- Modify: `README.md` (link the runbook), `docs/architecture/overview.md` (§6 paper fallback as built and remove "covered in Plan 5", §7 Backups as built, §8: row 5 = "Go-live: import, backups, runbook, paper Delivery Notes", add row 6 "Dashboard"), `GLOSSARY.md` (add **Paper Delivery Note**: "A pre-printed Delivery Note (`BLP-<PLANT>-NNNNNN`) used while the system is unreachable, entered afterwards as an exited Withdrawal." _Avoid_: BL manuel)

- [ ] **Step 1: Write `docs/ops/runbook.md`**, with these sections, each as numbered commands an operator can paste:
  1. **Server prerequisites:** Docker + Compose plugin, `rclone` (`rclone config` for the remote), DNS A record, ports 80/443 open.
  2. **First install:** clone, `.env` from `.env.example`, `docker compose … up -d --build`, `smoke.sh https://<domain>`, `oualimp create-admin` via `docker compose exec api`.
  3. **Go-live checklist:**
     - Plants, Price Lists, users and role ceilings entered.
     - Customer CSV exported from the old system.
     - `import-customers` dry run, fixes, `--commit`, then spot-check three balances against the old system.
     - Paper booklets printed per Plant (`BLP-<code>-000001…`).
     - First backup run by hand.
  4. **Updates:** `backup.sh` first, `git pull`, `up -d --build` (migrations run in the entrypoint), `smoke.sh`.
  5. **Backups:**
     - The crontab lines `30 1 * * * cd /opt/oualimp && sh infrastructure/ops/backup.sh` and `0 4 1 * * cd /opt/oualimp && sh infrastructure/ops/restore-check.sh`.
     - Where the files are.
     - `audit-verify` monthly, and comparing its head with the newest `.audit`.
  6. **Disaster restore:** stop `api`, recreate the database from a `.dump` with `pg_restore --clean --if-exists`, start `api`, `audit-verify`, `smoke.sh`.
  7. **Outage procedure:**
     - The Agent writes a paper BL, and the guard signs it and writes the exit time.
     - After the outage, enter each paper BL from its Order page.
     - If a load exceeds the remaining quantity, get the increase confirmed first.
     - Keep the sheets.

- [ ] **Step 2: Write `walk-plan5.sh`** in the style of `walk-plan4.sh`, against the prod stack. It covers:
  - `import-customers` dry run, then `--commit`, on a three-row sample CSV.
  - The balances of the imported Customers through the API.
  - A paper Withdrawal on a confirmed Order.
  - A second entry of the same number refused with 409.
  - `backup.sh` + `restore-check.sh`.

- [ ] **Step 3: Verify.** Run `docker compose -f infrastructure/docker/compose.prod.yml --env-file infrastructure/docker/.env up -d --build && sh infrastructure/docker/walk-plan5.sh` → every step prints `ok`. Then run `pnpm test:api` and `pnpm --filter web test` → all pass.

- [ ] **Step 4: Commit** `docs: go-live runbook, plan 5 walk script`
