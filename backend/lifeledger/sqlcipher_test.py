"""Isolated SQLCipher checks against a disposable synthetic database."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


class SqlcipherTestError(RuntimeError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _cli_path() -> Path:
    configured = os.environ.get("LIFELEDGER_SQLCIPHER_CLI")
    if configured:
        executable = Path(configured)
    else:
        executable = Path(__file__).parent / "sqlcipher" / (
            "sqlite3.exe" if sys.platform == "win32" else "sqlite3"
        )
    if not executable.is_file():
        raise SqlcipherTestError("sqlcipher_engine_unavailable")
    return executable


def _run_cli(
    executable: Path,
    database: Path,
    sql: str,
    *,
    key: bytes | None = None,
) -> subprocess.CompletedProcess[str]:
    script = ""
    if key is not None:
        script = f'PRAGMA key = "x\'{key.hex()}\'";\n'
    script += sql
    environment = os.environ.copy()
    environment["PATH"] = str(executable.parent) + os.pathsep + environment.get("PATH", "")
    try:
        return subprocess.run(
            [str(executable), "-batch", "-bail", str(database)],
            input=script,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
            cwd=database.parent,
            env=environment,
        )
    except subprocess.TimeoutExpired as exc:
        raise SqlcipherTestError("sqlcipher_test_timed_out") from exc
    except OSError as exc:
        raise SqlcipherTestError("sqlcipher_test_launch_failed") from exc


def run_sqlcipher_test() -> dict[str, str | bool]:
    executable = _cli_path()
    directory = tempfile.mkdtemp(prefix="lifeledger-sqlcipher-test-")
    try:
        database = Path(directory) / "probe.db"
        key = os.urandom(32)
        wrong_key = os.urandom(32)
        marker = f"SYNTHETIC_LIFELEDGER_{os.urandom(16).hex()}"

        created = _run_cli(
            executable,
            database,
            "PRAGMA temp_store=MEMORY;\n"
            "CREATE TABLE probe(marker TEXT NOT NULL);\n"
            f"INSERT INTO probe VALUES('{marker}');\n"
            "PRAGMA cipher_integrity_check;\n"
            "PRAGMA cipher_status;\n"
            "PRAGMA compile_options;\n"
            "PRAGMA cipher_version;\n",
            key=key,
        )
        if created.returncode != 0:
            raise SqlcipherTestError("sqlcipher_database_create_failed")
        version = next(
            (line.strip() for line in created.stdout.splitlines() if "4.17.0" in line),
            None,
        )
        if version is None:
            raise SqlcipherTestError("sqlcipher_engine_version_mismatch")
        if "ok" not in created.stdout.splitlines():
            raise SqlcipherTestError("sqlcipher_integrity_check_failed")
        compile_options = set(created.stdout.splitlines())
        if "1" not in compile_options:
            raise SqlcipherTestError("sqlcipher_codec_inactive")
        if not {"TEMP_STORE=2", "TEMP_STORE=3"} & compile_options:
            raise SqlcipherTestError("sqlcipher_temp_storage_not_in_memory")
        contents = database.read_bytes()
        if marker.encode() in contents or contents.startswith(b"SQLite format 3\x00"):
            raise SqlcipherTestError("sqlcipher_plaintext_detected")

        opened = _run_cli(
            executable,
            database,
            "SELECT marker FROM probe;\nPRAGMA cipher_integrity_check;\n",
            key=key,
        )
        if opened.returncode != 0 or marker not in opened.stdout:
            raise SqlcipherTestError("sqlcipher_correct_key_failed")
        if "ok" not in opened.stdout.splitlines():
            raise SqlcipherTestError("sqlcipher_integrity_check_failed")

        rejected = _run_cli(
            executable,
            database,
            "SELECT marker FROM probe;\n",
            key=wrong_key,
        )
        if rejected.returncode == 0 or marker in rejected.stdout:
            raise SqlcipherTestError("sqlcipher_wrong_key_not_rejected")

        tampered_database = Path(directory) / "tampered.db"
        shutil.copyfile(database, tampered_database)
        tampered_contents = bytearray(tampered_database.read_bytes())
        tampered_contents[128] ^= 1
        tampered_database.write_bytes(tampered_contents)
        tampered = _run_cli(
            executable,
            tampered_database,
            "SELECT marker FROM probe;\n",
            key=key,
        )
        if tampered.returncode == 0 or marker in tampered.stdout:
            raise SqlcipherTestError("sqlcipher_tamper_not_rejected")

        result: dict[str, str | bool] = {
            "engine_version": version,
            "database_encrypted": True,
            "temp_storage_in_memory": True,
            "correct_key_accepted": True,
            "wrong_key_rejected": True,
            "tampering_rejected": True,
            "temporary_files_removed": False,
        }
    finally:
        shutil.rmtree(directory)
    if Path(directory).exists():
        raise SqlcipherTestError("sqlcipher_temporary_files_not_removed")
    result["temporary_files_removed"] = True
    return result
