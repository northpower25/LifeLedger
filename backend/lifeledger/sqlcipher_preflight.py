"""Fail-closed SQLCipher runtime verification for test and CI environments."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import subprocess
import sys
from dataclasses import asdict, dataclass
from importlib import metadata
from pathlib import Path
from typing import Any


BACKEND = Path(__file__).parents[1]
DEFAULT_MANIFEST = BACKEND / "toolchain" / "sqlcipher.json"


class SqlcipherPreflightError(RuntimeError):
    pass


@dataclass(frozen=True)
class RuntimeFacts:
    python_version: str
    platform: str
    binding_version: str
    native_library: str
    native_library_sha256: str
    sqlcipher_version: str | None
    sqlite_version: str | None
    cipher_status: str | None
    compile_options: tuple[str, ...]
    temp_store: int | None
    crypto_provider: str | None
    crypto_provider_version: str | None
    native_dependencies: tuple[str, ...]
    crypto_runtime: str | None
    crypto_runtime_sha256: str | None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _single_value(database, pragma: str) -> str | None:
    value = database.execute(f"PRAGMA {pragma}").fetchone()
    if value is None:
        return None
    return str(value[0])


def collect_runtime_facts() -> RuntimeFacts:
    try:
        from sqlcipher3 import _sqlite3
        from .sqlcipher_driver import sqlite
    except ImportError as exc:
        raise SqlcipherPreflightError(
            "sqlcipher3 binding is unavailable; no standard-SQLite fallback is permitted."
        ) from exc

    native_path = Path(_sqlite3.__file__).resolve()
    connection = sqlite.connect(":memory:")
    try:
        connection.execute(
            "PRAGMA key = \"x'000102030405060708090a0b0c0d0e0f"
            "101112131415161718191a1b1c1d1e1f'\""
        )
        connection.execute("PRAGMA temp_store = MEMORY")
        facts = {
            "sqlcipher_version": _single_value(connection, "cipher_version"),
            "sqlite_version": connection.execute(
                "SELECT sqlite_version()"
            ).fetchone()[0],
            "cipher_status": _single_value(connection, "cipher_status"),
            "compile_options": tuple(
                sorted(
                    row[0]
                    for row in connection.execute("PRAGMA compile_options").fetchall()
                )
            ),
            "temp_store": int(
                connection.execute("PRAGMA temp_store").fetchone()[0]
            ),
            "crypto_provider": _single_value(connection, "cipher_provider"),
            "crypto_provider_version": _single_value(
                connection, "cipher_provider_version"
            ),
        }
    finally:
        connection.close()

    dependencies: tuple[str, ...] = ()
    crypto_runtime = None
    crypto_runtime_sha256 = None
    if sys.platform.startswith("linux"):
        command = subprocess.run(
            ["ldd", str(native_path)],
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )
        if command.returncode != 0:
            raise SqlcipherPreflightError(
                "The native SQLCipher binding dependency graph could not be inspected."
            )
        dependencies = tuple(
            line.strip() for line in command.stdout.splitlines() if line.strip()
        )
    elif os.name == "nt":
        configured = os.environ.get("LIFELEDGER_SQLCIPHER_CRYPTO_DLL")
        if configured:
            crypto_path = Path(configured).resolve()
            if not crypto_path.is_file():
                raise SqlcipherPreflightError(
                    "The configured SQLCipher crypto runtime is missing."
                )
            crypto_runtime = str(crypto_path)
            crypto_runtime_sha256 = _sha256(crypto_path)

    return RuntimeFacts(
        python_version=platform.python_version(),
        platform=f"{sys.platform}/{platform.machine()}",
        binding_version=metadata.version("sqlcipher3"),
        native_library=str(native_path),
        native_library_sha256=_sha256(native_path),
        native_dependencies=dependencies,
        crypto_runtime=crypto_runtime,
        crypto_runtime_sha256=crypto_runtime_sha256,
        **facts,
    )


def verify_runtime_facts(facts: RuntimeFacts, manifest: dict[str, Any]) -> None:
    sqlcipher = manifest["sqlcipher"]
    openssl = manifest["openssl"]
    expected = {
        "Python": (
            facts.python_version,
            manifest["python"]["version"],
        ),
        "sqlcipher3": (
            facts.binding_version,
            manifest["sqlcipher3"]["version"],
        ),
        "SQLCipher": (
            facts.sqlcipher_version,
            sqlcipher["runtime_version"],
        ),
        "SQLite": (
            facts.sqlite_version,
            sqlcipher["sqlite_version"],
        ),
        "cipher_status": (facts.cipher_status, "1"),
        "crypto_provider": (facts.crypto_provider, openssl["provider"]),
    }
    for name, (actual, required) in expected.items():
        if actual != required:
            raise SqlcipherPreflightError(
                f"{name} mismatch: required {required!r}, got {actual!r}."
            )

    if not facts.crypto_provider_version or not facts.crypto_provider_version.startswith(
        openssl["provider_version_prefix"]
    ):
        raise SqlcipherPreflightError(
            "OpenSSL provider version does not match the pinned 3.0.13 runtime."
        )
    options = set(facts.compile_options)
    if not options.intersection(sqlcipher["compile_temp_store_options"]):
        raise SqlcipherPreflightError(
            "SQLCipher lacks an approved TEMP_STORE compile option."
        )
    missing = set(sqlcipher["required_compile_options"]) - options
    if missing:
        raise SqlcipherPreflightError(
            f"SQLCipher compile options are incomplete: {sorted(missing)}."
        )
    if facts.temp_store != 2:
        raise SqlcipherPreflightError(
            "PRAGMA temp_store is not MEMORY (2) after connection initialization."
        )
    if not facts.native_library_sha256 or len(facts.native_library_sha256) != 64:
        raise SqlcipherPreflightError("Native binding identity is unavailable.")
    if facts.platform.startswith("linux") and any(
        "libcrypto.so" in dependency
        or "libsqlcipher" in dependency.lower()
        for dependency in facts.native_dependencies
    ):
        raise SqlcipherPreflightError(
            "Linux binding is dynamically linked to an unpinned crypto or "
            "SQLCipher library."
        )
    if facts.platform.startswith("win32") and (
        not facts.crypto_runtime
        or not facts.crypto_runtime_sha256
        or len(facts.crypto_runtime_sha256) != 64
    ):
        raise SqlcipherPreflightError(
            "Windows crypto runtime identity is unavailable."
        )


def run_preflight(manifest_path: Path = DEFAULT_MANIFEST) -> RuntimeFacts:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    facts = collect_runtime_facts()
    verify_runtime_facts(facts, manifest)
    return facts
