"""Isolated SQLCipher CLI and opt-in LifeLedger diagnostic checks."""

import os
import subprocess
from pathlib import Path

import pytest


pytestmark = pytest.mark.sqlcipher


@pytest.fixture
def sqlcipher_cli() -> Path:
    configured = os.environ.get("LIFELEDGER_SQLCIPHER_CLI")
    if not configured:
        pytest.fail(
            "Set LIFELEDGER_SQLCIPHER_CLI to the pinned SQLCipher CLI; "
            "the security suite must not silently skip a missing dependency."
        )
    executable = Path(configured)
    if not executable.is_file():
        pytest.fail("LIFELEDGER_SQLCIPHER_CLI does not point to a file")
    return executable


def _run_cli(executable: Path, database: Path, key: bytes, sql: str) -> subprocess.CompletedProcess[str]:
    script = f'PRAGMA key = "x\'{key.hex()}\'";\n{sql}\n'
    return subprocess.run(
        [str(executable), "-batch", "-bail", str(database)],
        input=script,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def test_pinned_sqlcipher_encrypts_and_checks_pages(sqlcipher_cli: Path, tmp_path: Path):
    database = tmp_path / "synthetic.db"
    key = os.urandom(32)
    marker = "SYNTHETIC_LIFELEDGER_MARKER_2026"

    created = _run_cli(
        sqlcipher_cli,
        database,
        key,
        "PRAGMA cipher_version; PRAGMA cipher_status; PRAGMA compile_options; "
        "CREATE TABLE sample(value TEXT); "
        f"INSERT INTO sample VALUES('{marker}');",
    )
    assert created.returncode == 0
    assert "4.17.0 community" in created.stdout.splitlines()
    assert "1" in created.stdout.splitlines()
    assert "TEMP_STORE=2" in created.stdout.splitlines() or "TEMP_STORE=3" in created.stdout.splitlines()
    assert marker.encode() not in database.read_bytes()
    assert not database.read_bytes().startswith(b"SQLite format 3\x00")

    checked = _run_cli(
        sqlcipher_cli, database, key, "SELECT value FROM sample; PRAGMA cipher_integrity_check;"
    )
    assert checked.returncode == 0
    assert checked.stdout.splitlines()[-1] == marker

    wrong_key = _run_cli(sqlcipher_cli, database, os.urandom(32), "SELECT value FROM sample;")
    assert wrong_key.returncode != 0

    data = bytearray(database.read_bytes())
    data[128] ^= 1
    database.write_bytes(data)
    tampered = _run_cli(sqlcipher_cli, database, key, "SELECT value FROM sample;")
    assert tampered.returncode != 0


def test_lifeledger_diagnostic_uses_the_pinned_engine(sqlcipher_cli: Path):
    from lifeledger.sqlcipher_test import run_sqlcipher_test

    result = run_sqlcipher_test()
    assert result == {
        "engine_version": "4.17.0 community",
        "database_encrypted": True,
        "temp_storage_in_memory": True,
        "correct_key_accepted": True,
        "wrong_key_rejected": True,
        "tampering_rejected": True,
        "temporary_files_removed": True,
    }
