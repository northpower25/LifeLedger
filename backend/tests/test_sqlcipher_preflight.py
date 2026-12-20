import json
import os
import hashlib
from dataclasses import replace
from pathlib import Path

import pytest

from lifeledger.sqlcipher_preflight import (
    RuntimeFacts,
    SqlcipherPreflightError,
    run_preflight,
    verify_runtime_facts,
)


pytestmark = pytest.mark.security_negative
MANIFEST = json.loads(
    (Path(__file__).parents[1] / "toolchain" / "sqlcipher.json").read_text(
        encoding="utf-8"
    )
)


def _valid_facts() -> RuntimeFacts:
    windows = os.name == "nt"
    return RuntimeFacts(
        python_version="3.12.3",
        platform="win32/AMD64" if windows else "linux/x86_64",
        binding_version="0.6.3",
        native_library="/synthetic/sqlcipher3/_sqlite3.so",
        native_library_sha256="a" * 64,
        cli_library="C:/synthetic/sqlite3.exe" if windows else "/synthetic/sqlite3",
        cli_library_sha256="c" * 64,
        sqlcipher_version="4.17.0 community",
        sqlite_version="3.53.3",
        cipher_status="1",
        compile_options=(
            "EXTRA_INIT=sqlcipher_extra_init",
            "EXTRA_SHUTDOWN=sqlcipher_extra_shutdown",
            "COMPILER=gcc-13.3.0",
            "HAS_CODEC",
            "TEMP_STORE=2",
            "THREADSAFE=1",
        ),
        temp_store=2,
        crypto_provider="openssl",
        crypto_provider_version="OpenSSL 3.0.13 30 Jan 2024",
        native_dependencies=("/synthetic/libc.so.6",),
        crypto_runtime="C:/synthetic/libcrypto-3-x64.dll" if windows else None,
        crypto_runtime_sha256=("b" * 64) if windows else None,
    )


def _valid_inventory() -> dict:
    facts = _valid_facts()
    platform = facts.platform.split("/", 1)[0]
    artifacts = {
        Path(facts.cli_library).name: {"sha256": facts.cli_library_sha256},
    }
    if facts.crypto_runtime:
        artifacts[Path(facts.crypto_runtime).name] = {
            "sha256": facts.crypto_runtime_sha256
        }
    return {
        "inventory_version": 1,
        "platform": platform,
        "native_binding_sha256": facts.native_library_sha256,
        "artifacts": artifacts,
        "input_files": {
            "toolchain": hashlib.sha256(
                (Path(__file__).parents[1] / "toolchain" / "sqlcipher.json").read_bytes()
            ).hexdigest(),
            "requirements_test_lock": hashlib.sha256(
                (Path(__file__).parents[1] / "requirements-test.lock.txt").read_bytes()
            ).hexdigest(),
            "requirements_build_lock": hashlib.sha256(
                (Path(__file__).parents[1] / "requirements-build.lock.txt").read_bytes()
            ).hexdigest(),
            "requirements_package_lock": hashlib.sha256(
                (Path(__file__).parents[1] / "requirements-package.lock.txt").read_bytes()
            ).hexdigest(),
        },
        "source_archives": {
            "sqlcipher": MANIFEST["sqlcipher"]["archive_sha256"],
            "openssl": MANIFEST["openssl"]["archive_sha256"],
            "sqlcipher3": MANIFEST["sqlcipher3"]["archive_sha256"],
        },
        "source_commits": {
            "sqlcipher": MANIFEST["sqlcipher"]["commit"],
            "openssl": MANIFEST["openssl"]["commit"],
        },
    }


def test_preflight_accepts_the_exact_pinned_runtime():
    verify_runtime_facts(_valid_facts(), MANIFEST, _valid_inventory())


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("python_version", "3.12.4", "Python"),
        ("binding_version", "0.6.2", "sqlcipher3"),
        ("sqlcipher_version", "4.16.0 community", "SQLCipher"),
        ("sqlite_version", "3.50.0", "SQLite"),
        ("cipher_status", "0", "cipher_status"),
        ("temp_store", 1, "temp_store"),
        ("crypto_provider", "libtomcrypt", "crypto_provider"),
        ("crypto_provider_version", "OpenSSL 3.0.12", "provider version"),
    ],
)
def test_preflight_rejects_unapproved_runtime_metadata(field, value, message):
    with pytest.raises(SqlcipherPreflightError, match=message):
        verify_runtime_facts(
            replace(_valid_facts(), **{field: value}),
            MANIFEST,
            _valid_inventory(),
        )


def test_preflight_rejects_missing_secure_compile_options():
    facts = replace(
        _valid_facts(),
        compile_options=(
            "EXTRA_INIT=sqlcipher_extra_init",
            "EXTRA_SHUTDOWN=sqlcipher_extra_shutdown",
            "COMPILER=gcc-13.3.0",
            "HAS_CODEC",
            "THREADSAFE=1",
        ),
    )
    with pytest.raises(SqlcipherPreflightError, match="TEMP_STORE"):
        verify_runtime_facts(facts, MANIFEST, _valid_inventory())


def test_preflight_rejects_wrong_linux_compiler_identity():
    facts = replace(
        _valid_facts(),
        compile_options=tuple(
            option.replace("gcc-13.3.0", "gcc-14.2.0")
            for option in _valid_facts().compile_options
        ),
    )
    with pytest.raises(SqlcipherPreflightError, match="compiler identity"):
        verify_runtime_facts(facts, MANIFEST, _valid_inventory())


def test_preflight_rejects_an_unpinned_dynamic_linux_crypto_library():
    facts = replace(
        _valid_facts(),
        platform="linux/x86_64",
        native_dependencies=(
            "libcrypto.so.3 => /unverified/system/libcrypto.so.3",
        ),
    )
    with pytest.raises(SqlcipherPreflightError, match="dynamically linked"):
        verify_runtime_facts(facts, MANIFEST, _valid_inventory())


def test_preflight_does_not_accept_an_unidentified_native_binary():
    facts = replace(_valid_facts(), native_library_sha256="")
    with pytest.raises(SqlcipherPreflightError, match="binding hash"):
        verify_runtime_facts(facts, MANIFEST, _valid_inventory())


def test_preflight_rejects_native_binding_not_in_build_inventory():
    inventory = _valid_inventory()
    inventory["native_binding_sha256"] = "f" * 64
    with pytest.raises(SqlcipherPreflightError, match="binding hash"):
        verify_runtime_facts(_valid_facts(), MANIFEST, inventory)


def test_preflight_rejects_cli_not_in_build_inventory():
    inventory = _valid_inventory()
    cli_name = Path(_valid_facts().cli_library).name
    inventory["artifacts"][cli_name]["sha256"] = "f" * 64
    with pytest.raises(SqlcipherPreflightError, match="CLI hash"):
        verify_runtime_facts(_valid_facts(), MANIFEST, inventory)


def test_preflight_rejects_wrong_loaded_windows_crypto_runtime():
    facts = replace(
        _valid_facts(),
        platform="win32/AMD64",
        crypto_runtime="C:/synthetic/libcrypto-3-x64.dll",
        crypto_runtime_sha256="b" * 64,
    )
    inventory = {
        "inventory_version": 1,
        "platform": "win32",
        "native_binding_sha256": facts.native_library_sha256,
        "artifacts": {
            Path(facts.cli_library).name: {
                "sha256": facts.cli_library_sha256
            },
            Path(facts.crypto_runtime).name: {"sha256": "e" * 64},
        },
    }
    with pytest.raises(SqlcipherPreflightError, match="crypto DLL hash"):
        verify_runtime_facts(facts, MANIFEST, inventory)


def test_preflight_rejects_inventory_with_other_pinned_inputs(tmp_path, monkeypatch):
    inventory = _valid_inventory()
    inventory["input_files"]["toolchain"] = "0" * 64
    inventory_path = tmp_path / "build-inventory.json"
    inventory_path.write_text(json.dumps(inventory), encoding="utf-8")
    monkeypatch.setenv("LIFELEDGER_SQLCIPHER_BUILD_INVENTORY", str(inventory_path))
    monkeypatch.setattr(
        "lifeledger.sqlcipher_preflight.collect_runtime_facts",
        lambda: _valid_facts(),
    )
    with pytest.raises(SqlcipherPreflightError, match="current pinned inputs"):
        run_preflight()


def test_preflight_rejects_windows_inventory_with_other_package_lock(
    tmp_path, monkeypatch
):
    inventory = _valid_inventory()
    inventory["platform"] = "win32"
    inventory["input_files"]["requirements_package_lock"] = "0" * 64
    inventory_path = tmp_path / "build-inventory.json"
    inventory_path.write_text(json.dumps(inventory), encoding="utf-8")
    monkeypatch.setenv("LIFELEDGER_SQLCIPHER_BUILD_INVENTORY", str(inventory_path))
    monkeypatch.setattr(
        "lifeledger.sqlcipher_preflight.collect_runtime_facts",
        lambda: _valid_facts(),
    )
    with pytest.raises(SqlcipherPreflightError, match="current pinned inputs"):
        run_preflight()
