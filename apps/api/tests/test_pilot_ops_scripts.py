"""The pilot's deploy, backup and restore-check scripts (infrastructure/ops/*-pilot.sh, ADR 0007), run as
processes with fake psql, pg_dump, pg_restore, createdb, dropdb, age, oualimp, alembic and curl first
on PATH. Each
fake logs its arguments to calls.log; its behaviour is set through FAKE_* variables."""

import os
import pathlib
import shutil
import subprocess

import pytest

REPO = pathlib.Path(__file__).parents[3]
SH = shutil.which("sh")

pytestmark = pytest.mark.skipif(SH is None, reason="needs a POSIX sh")

FAKES = {
    "psql": r"""
echo "psql $*" >> "$FAKE_LOG"
case "$*" in
  *"order by seq desc"*) [ -n "${FAKE_HEAD_FAILS:-}" ] && exit 2; printf '%s\n' "${FAKE_HEAD-42 abc}" ;;
  *"where seq ="*) printf '%s\n' "${FAKE_FOUND_HASH-abc}" ;;
  *"count(*)"*) [ -n "${FAKE_COUNT_FAILS:-}" ] && exit 1; echo 3 ;;
esac
""",
    "pg_dump": r"""
echo "pg_dump $*" >> "$FAKE_LOG"
[ -n "${FAKE_DUMP_FAILS:-}" ] && exit 1
printf '%s' "${FAKE_DUMP-PGDMP data}"
""",
    "pg_restore": r"""
echo "pg_restore $*" >> "$FAKE_LOG"
cat > /dev/null
[ -z "${FAKE_RESTORE_FAILS:-}" ]
""",
    "createdb": 'echo "createdb $*" >> "$FAKE_LOG"',
    "dropdb": 'echo "dropdb $*" >> "$FAKE_LOG"',
    # age -r R -o OUT IN (encrypt) or age -d -i KEY -o OUT IN (decrypt): copies IN to OUT. Like the real
    # age, decrypting an empty plaintext creates no OUT (age opens its output on the first byte written).
    "age": r"""
echo "age $*" >> "$FAKE_LOG"
[ -n "${FAKE_AGE_FAILS:-}" ] && exit 1
decrypt=""
while [ $# -gt 1 ]; do
  case "$1" in -o) out="$2"; shift 2 ;; -r|-i) shift 2 ;; -d) decrypt=1; shift ;; *) shift ;; esac
done
if [ -n "$decrypt" ] && [ ! -s "$1" ]; then exit 0; fi
cp "$1" "$out"
""",
    "alembic": r"""
echo "alembic $*" >> "$FAKE_LOG"
case "$1" in
  upgrade) [ -z "${FAKE_MIGRATE_FAILS:-}" ] ;;
  current) echo "0012_example (head)" ;;
esac
""",
    # Answers by URL: the deploy hooks, Render's deploy status (one FAKE_STATUSES word per call), health.
    "curl": r"""
for last; do :; done
echo "curl $*" >> "$FAKE_LOG"
case "$last" in
  *srv-api-hook*) echo '{"deploy":{"id":"dep-d1"}}' ;;
  */deploys/dep-d1)
    n=$(grep -c "deploys/dep-d1" "$FAKE_LOG")
    status=$(echo "${FAKE_STATUSES:-live}" | tr ' ' '
' | sed -n "${n}p")
    [ -n "$status" ] || status=$(echo "${FAKE_STATUSES:-live}" | tr ' ' '
' | tail -1)
    echo "{\"id\": \"dep-d1\", \"status\": \"$status\"}" ;;
  */api/health) [ -z "${FAKE_HEALTH_FAILS:-}" ] || exit 22; echo '{"status":"ok"}' ;;
  *srv-web-hook*) echo '{"deploy":{"id":"dep-w1"}}' ;;
esac
""",
    "oualimp": r"""
echo "oualimp $* PGPASSWORD=${PGPASSWORD:-}" >> "$FAKE_LOG"
exit "${FAKE_VERIFY_STATUS:-0}"
""",
}


@pytest.fixture
def run(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, body in FAKES.items():
        (bin_dir / name).write_bytes(f"#!/bin/sh\n{body.strip()}\n".encode())
        (bin_dir / name).chmod(0o755)
    log = tmp_path / "calls.log"
    log.write_text("")

    def run(script: str, *args: str, **env: str) -> subprocess.CompletedProcess[str]:
        base = {
            "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
            "FAKE_LOG": str(log),
            "PGHOST": "db.example",
            "PGUSER": "oualimp",
            "PGPASSWORD": "owner-secret",
            "PGDATABASE": "oualimp",
        }
        return subprocess.run(
            [SH, f"infrastructure/ops/{script}", *args],
            cwd=REPO,
            env={**base, **env},
            capture_output=True,
            text=True,
        )

    run.log = log  # type: ignore[attr-defined]
    return run


RECIPIENT = "age1qqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqq"


# backup-pilot.sh OUT_DIR


def backup(run, out: pathlib.Path, **env: str):
    return run("backup-pilot.sh", str(out), BACKUP_AGE_RECIPIENT=RECIPIENT, **env)


def test_backup_writes_the_encrypted_dump_and_audit_head_and_nothing_else(run, tmp_path):
    out = tmp_path / "out"
    r = backup(run, out)
    assert r.returncode == 0, r.stderr
    files = sorted(p.name for p in out.iterdir())
    assert len(files) == 2
    dump, audit = files[1], files[0]
    assert audit.startswith("oualimp-") and audit.endswith(".audit.age")
    assert dump == audit.replace(".audit.age", ".dump.age")
    assert (out / dump).read_text() == "PGDMP data"
    assert (out / audit).read_text().strip() == "42 abc"
    log = run.log.read_text()
    assert f"-r {RECIPIENT}" in log
    assert "pg_dump -Fc" in log
    assert log.index("order by seq desc") < log.index("pg_dump")  # head first: the dump always contains it
    assert "owner-secret" not in r.stdout + r.stderr


def test_backup_of_an_empty_dump_fails_and_leaves_nothing(run, tmp_path):
    out = tmp_path / "out"
    r = backup(run, out, FAKE_DUMP="")
    assert r.returncode == 1
    assert "pg_dump" in r.stderr
    assert not any(out.iterdir())


def test_backup_fails_when_pg_dump_fails(run, tmp_path):
    out = tmp_path / "out"
    assert backup(run, out, FAKE_DUMP_FAILS="1").returncode == 1
    assert not any(out.iterdir())


def test_backup_fails_when_the_audit_head_cannot_be_read(run, tmp_path):
    out = tmp_path / "out"
    r = backup(run, out, FAKE_HEAD_FAILS="1")
    assert r.returncode == 1
    assert "audit head" in r.stderr
    assert "pg_dump" not in run.log.read_text()


def test_backup_fails_when_encryption_fails(run, tmp_path):
    out = tmp_path / "out"
    assert backup(run, out, FAKE_AGE_FAILS="1").returncode == 1
    assert not any(out.iterdir())


def test_backup_without_a_directory_or_recipient_is_a_usage_error(run, tmp_path):
    r = run("backup-pilot.sh", BACKUP_AGE_RECIPIENT=RECIPIENT)
    assert r.returncode == 2 and "usage" in r.stderr
    r = run("backup-pilot.sh", str(tmp_path / "out"))
    assert r.returncode == 2 and "BACKUP_AGE_RECIPIENT" in r.stderr
    assert run.log.read_text() == ""


# restore-check-pilot.sh BACKUP.dump.age


@pytest.fixture
def backup_files(tmp_path):
    (tmp_path / "oualimp-20261202-003000.dump.age").write_text("PGDMP data")
    (tmp_path / "oualimp-20261202-003000.audit.age").write_text("42 abc\n")
    key = tmp_path / "key.txt"
    key.write_text("AGE-SECRET-KEY-1...")
    return tmp_path / "oualimp-20261202-003000.dump.age", key


def restore_check(run, backup_files, **env: str):
    dump, key = backup_files
    return run("restore-check-pilot.sh", str(dump), BACKUP_AGE_KEY_FILE=str(key), **env)


def test_restore_check_restores_checks_the_head_and_verifies_the_chain(run, backup_files):
    r = restore_check(run, backup_files)
    assert r.returncode == 0, r.stderr
    assert "audit head #42 found" in r.stdout
    assert "customer: 3 rows" in r.stdout
    assert r.stdout.strip().endswith(f"restore check ok: {backup_files[0]}")
    log = run.log.read_text()
    assert f"-d -i {backup_files[1]}" in log
    assert "pg_restore --no-owner --no-privileges --exit-on-error -d oualimp_restore_check" in log
    assert (
        "oualimp audit-verify --database-url postgresql+psycopg://oualimp@db.example:5432/oualimp_restore_check" in log
    )
    assert log.rstrip().splitlines()[-1] == "dropdb --if-exists oualimp_restore_check"  # always cleaned up


def test_restore_check_of_a_backup_taken_before_any_audit_event(run, backup_files):
    """A new database has no audit event: the recorded head is empty, and so is its decryption."""
    dump, _ = backup_files
    dump.with_name("oualimp-20261202-003000.audit.age").write_text("")
    r = restore_check(run, backup_files)
    assert r.returncode == 0, r.stderr
    assert "the audit trail was empty when this backup was taken" in r.stdout
    assert r.stdout.strip().endswith(f"restore check ok: {dump}")


def test_restore_check_fails_on_an_audit_head_mismatch(run, backup_files):
    r = restore_check(run, backup_files, FAKE_FOUND_HASH="tampered")
    assert r.returncode == 1
    assert "audit head mismatch" in r.stderr


def test_restore_check_fails_when_the_chain_does_not_verify(run, backup_files):
    r = restore_check(run, backup_files, FAKE_VERIFY_STATUS="1")
    assert r.returncode == 1
    assert "audit-verify failed" in r.stderr


def test_restore_check_fails_when_a_table_is_missing(run, backup_files):
    r = restore_check(run, backup_files, FAKE_COUNT_FAILS="1")
    assert r.returncode == 1
    assert "table customer is missing" in r.stderr


def test_restore_check_fails_when_pg_restore_fails(run, backup_files):
    r = restore_check(run, backup_files, FAKE_RESTORE_FAILS="1")
    assert r.returncode == 1
    assert "pg_restore" in r.stderr
    assert "dropdb --if-exists oualimp_restore_check" in run.log.read_text().rstrip().splitlines()[-1]


def test_restore_check_without_a_backup_or_key_is_a_usage_error(run, backup_files, tmp_path):
    dump, key = backup_files
    r = run("restore-check-pilot.sh", BACKUP_AGE_KEY_FILE=str(key))
    assert r.returncode == 2 and "usage" in r.stderr
    r = run("restore-check-pilot.sh", str(dump))
    assert r.returncode == 2 and "BACKUP_AGE_KEY_FILE" in r.stderr
    r = run("restore-check-pilot.sh", str(tmp_path / "missing.dump.age"), BACKUP_AGE_KEY_FILE=str(key))
    assert r.returncode == 2
    (tmp_path / "oualimp-20261202-003000.audit.age").unlink()
    r = run("restore-check-pilot.sh", str(dump), BACKUP_AGE_KEY_FILE=str(key))
    assert r.returncode == 2 and "audit" in r.stderr
    assert run.log.read_text() == ""


# deploy-pilot.sh: migrate as the owner, then the API (waited for until live), then the web app.

DEPLOY_ENV = {
    "RENDER_API_DEPLOY_HOOK": "https://api.render.com/deploy/srv-api-hook?key=k1",
    "RENDER_WEB_DEPLOY_HOOK": "https://api.render.com/deploy/srv-web-hook?key=k2",
    "RENDER_API_KEY": "rnd_secret",
    "RENDER_API_SERVICE_ID": "srv-api",
    "SITE_URL": "https://oualimp.onrender.com",
    "DEPLOY_SHA": "abc123",
    "POLL_INTERVAL": "0",
}


def deploy(run, **env: str):
    return run("deploy-pilot.sh", **{**DEPLOY_ENV, **env})


def test_deploy_migrates_then_waits_for_the_api_then_deploys_the_web_app(run):
    r = deploy(run, FAKE_STATUSES="build_in_progress update_in_progress live")
    assert r.returncode == 0, r.stderr
    log = run.log.read_text().splitlines()
    order = [
        next(i for i, line in enumerate(log) if marker in line)
        for marker in (
            "alembic upgrade head",
            "oualimp set-app-db-password",
            "srv-api-hook",
            "deploys/dep-d1",
            "/api/health",
            "srv-web-hook",
        )
    ]
    assert order == sorted(order)
    assert sum("deploys/dep-d1" in line for line in log) == 3  # polled until live
    assert "Authorization: Bearer rnd_secret" in run.log.read_text()
    assert "0012_example (head)" in r.stdout
    for secret in ("k1", "k2", "rnd_secret"):
        assert secret not in r.stdout + r.stderr


def test_both_services_deploy_the_migrated_commit_not_the_branch_head(run):
    """Two merges in a row: the deploy for the first must not ship the second, whose migration hasn't run."""
    assert deploy(run, DEPLOY_SHA="abc123").returncode == 0
    log = run.log.read_text()
    assert "srv-api-hook?key=k1&ref=abc123" in log
    assert "srv-web-hook?key=k2&ref=abc123" in log


def test_a_failed_migration_deploys_nothing(run):
    r = deploy(run, FAKE_MIGRATE_FAILS="1")
    assert r.returncode == 1
    assert "migration failed" in r.stderr
    assert "curl" not in run.log.read_text()


@pytest.mark.parametrize("status", ["build_failed", "update_failed", "canceled", "deactivated"])
def test_a_failed_api_deploy_stops_before_the_web_app(run, status):
    r = deploy(run, FAKE_STATUSES=f"build_in_progress {status}")
    assert r.returncode == 1
    assert status in r.stderr
    assert "srv-web-hook" not in run.log.read_text()


def test_an_api_deploy_that_never_goes_live_times_out(run):
    r = deploy(run, FAKE_STATUSES="build_in_progress", POLL_TIMEOUT="0")
    assert r.returncode == 1
    assert "not live" in r.stderr
    assert "srv-web-hook" not in run.log.read_text()


def test_an_unhealthy_api_stops_before_the_web_app(run):
    r = deploy(run, FAKE_HEALTH_FAILS="1")
    assert r.returncode == 1
    assert "srv-web-hook" not in run.log.read_text()


def test_deploy_without_its_settings_is_a_usage_error(run):
    for missing in ("RENDER_API_KEY", "DEPLOY_SHA"):
        env = {k: v for k, v in DEPLOY_ENV.items() if k != missing}
        r = run("deploy-pilot.sh", **env)
        assert r.returncode == 2 and missing in r.stderr
    assert run.log.read_text() == ""
