"""The shell helpers shared by the ops scripts (infrastructure/ops/common.sh)."""

import os
import pathlib
import shutil
import subprocess

import pytest

REPO = pathlib.Path(__file__).parents[3]
SH = shutil.which("sh")

pytestmark = pytest.mark.skipif(SH is None, reason="needs a POSIX sh")


def env_value(tmp_path: pathlib.Path, env_file: str, key: str) -> str:
    path = tmp_path / ".env"
    path.write_bytes(env_file.encode())
    result = subprocess.run(
        [SH, "-c", f'. infrastructure/ops/common.sh; printf "[%s]" "$(env_value {key})"'],
        cwd=REPO,
        env={"ENV_FILE": str(path), "PATH": os.environ["PATH"]},
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout


@pytest.mark.parametrize(
    "line, expected",
    [
        ('BACKUP_REMOTE="offsite:oualimp-backups"', "[offsite:oualimp-backups]"),
        ("BACKUP_REMOTE='offsite:oualimp backups'", "[offsite:oualimp backups]"),
        ("BACKUP_REMOTE=offsite:x", "[offsite:x]"),
        ('BACKUP_REMOTE="offsite:x"\r', "[offsite:x]"),  # saved on Windows
        ("BACKUP_REMOTE=\"'offsite:x'\"", "['offsite:x']"),  # only one pair is removed
        ('BACKUP_REMOTE="offsite:x', '["offsite:x]'),  # unbalanced: kept as written
        ("BACKUP_REMOTE=", "[]"),
    ],
)
def test_env_value_strips_one_pair_of_surrounding_quotes(tmp_path, line, expected):
    assert env_value(tmp_path, f"OTHER=1\n{line}\n", "BACKUP_REMOTE") == expected


def test_env_value_last_assignment_wins_and_absent_is_empty(tmp_path):
    assert env_value(tmp_path, 'BACKUP_DIR="/a"\nBACKUP_DIR="/b"\n', "BACKUP_DIR") == "[/b]"
    assert env_value(tmp_path, "OTHER=1\n", "BACKUP_DIR") == "[]"
