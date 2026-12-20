import json
import os
from dataclasses import replace
from pathlib import Path

import pytest

from lifeledger.sqlcipher_preflight import (
    RuntimeFacts,
    SqlcipherPreflightError,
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
        sqlcipher_version="4.17.0 community",
        sqlite_version="3.53.3",
        cipher_status="1",
        compile_options=(
            "EXTRA_INIT=sqlcipher_extra_init",
            "EXTRA_SHUTDOWN=sqlcipher_extra_shutdown",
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


def test_preflight_accepts_the_exact_pinned_runtime():
    verify_runtime_facts(_valid_facts(), MANIFEST)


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
        verify_runtime_facts(replace(_valid_facts(), **{field: value}), MANIFEST)


def test_preflight_rejects_missing_secure_compile_options():
    facts = replace(
        _valid_facts(),
        compile_options=(
            "EXTRA_INIT=sqlcipher_extra_init",
            "EXTRA_SHUTDOWN=sqlcipher_extra_shutdown",
            "HAS_CODEC",
            "THREADSAFE=1",
        ),
    )
    with pytest.raises(SqlcipherPreflightError, match="TEMP_STORE"):
        verify_runtime_facts(facts, MANIFEST)


def test_preflight_rejects_an_unpinned_dynamic_linux_crypto_library():
    facts = replace(
        _valid_facts(),
        platform="linux/x86_64",
        native_dependencies=(
            "libcrypto.so.3 => /unverified/system/libcrypto.so.3",
        ),
    )
    with pytest.raises(SqlcipherPreflightError, match="dynamically linked"):
        verify_runtime_facts(facts, MANIFEST)


def test_preflight_does_not_accept_an_unidentified_native_binary():
    facts = replace(_valid_facts(), native_library_sha256="")
    with pytest.raises(SqlcipherPreflightError, match="identity"):
        verify_runtime_facts(facts, MANIFEST)
