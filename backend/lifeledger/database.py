"""SQLCipher database access and the pre-database password key wrapper."""

from __future__ import annotations

import json
import os
import sqlite3 as plaintext_sqlite
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Literal

from cryptography.exceptions import InvalidTag

from .crypto import (
    ARGON2_MEMORY_KIB,
    ARGON2_PARALLELISM,
    ARGON2_TIME_COST,
    b64decode,
    b64encode,
    decrypt_bytes,
    derive_key,
    encrypt_bytes,
    new_salt,
)
from .sqlcipher_driver import sqlite

SCHEMA_VERSION = "2"
IDENTITY_VERSION = "3"
CRYPTO_VERSION = "1"
BACKUP_FORMAT_VERSION = "3"
SCHEMA = (Path(__file__).with_name("schema.sql")).read_text(encoding="utf-8")
MIGRATION_002 = (
    Path(__file__).with_name("migrations") / "002_sprint02_migration.sql"
).read_text(encoding="utf-8")
BOOTSTRAP_FORMAT = "lifeledger-database-bootstrap"
BOOTSTRAP_VERSION = 2
SQLITE_HEADER = b"SQLite format 3\x00"


class DatabaseBootstrapError(RuntimeError):
    """The local bootstrap wrapper is absent, invalid, or unsupported."""


class LegacyDatabaseError(RuntimeError):
    """An unencrypted or unsupported database was found and must not be opened."""


def bootstrap_path(path: str | Path) -> Path:
    database_path = Path(path)
    return database_path.with_suffix(database_path.suffix + ".bootstrap.json")


def has_plaintext_sqlite_header(path: str | Path) -> bool:
    candidate = Path(path)
    try:
        with candidate.open("rb") as database_file:
            return database_file.read(len(SQLITE_HEADER)) == SQLITE_HEADER
    except FileNotFoundError:
        return False


def create_database_key_wrapper(owner_id: str, password: str, data_key: bytes) -> tuple[bytes, bytes]:
    salt = new_salt()
    wrapping_key = derive_key(password, salt)
    wrapped_key = encrypt_bytes(
        wrapping_key, data_key, f"owner-key:{owner_id}".encode()
    )
    return salt, wrapped_key


def unlock_database_key(
    path: str | Path, password: str
) -> tuple[str, bytes] | None:
    record_path = bootstrap_path(path)
    try:
        record = json.loads(record_path.read_text(encoding="utf-8"))
        if (
            not isinstance(record, dict)
            or record.get("format") != BOOTSTRAP_FORMAT
            or type(record.get("version")) is not int
            or record["version"] != BOOTSTRAP_VERSION
            or record.get("identity_version", IDENTITY_VERSION) != IDENTITY_VERSION
            or record.get("crypto_version", CRYPTO_VERSION) != CRYPTO_VERSION
            or record.get(
                "backup_format_version", BACKUP_FORMAT_VERSION
            ) != BACKUP_FORMAT_VERSION
            or not isinstance(record.get("owner_id"), str)
            or not record["owner_id"]
            or record.get("kdf")
            != {
                "name": "Argon2id",
                "time_cost": ARGON2_TIME_COST,
                "memory_kib": ARGON2_MEMORY_KIB,
                "parallelism": ARGON2_PARALLELISM,
            }
            or record.get("cipher") != "AES-256-GCM"
        ):
            raise DatabaseBootstrapError("unsupported database bootstrap")
        wrappers = [(b64decode(record["salt"]), b64decode(record["wrapped_dek"]))]
        additional = record.get("additional_password")
        if additional is not None:
            if not isinstance(additional, dict) or set(additional) != {"salt", "wrapped_dek"}:
                raise DatabaseBootstrapError("invalid additional password wrapper")
            wrappers.append((b64decode(additional["salt"]), b64decode(additional["wrapped_dek"])))
        if any(len(salt) != 16 or len(wrapped) != 60 for salt, wrapped in wrappers):
            raise DatabaseBootstrapError("invalid database bootstrap")
    except FileNotFoundError as exc:
        raise DatabaseBootstrapError("database bootstrap is missing") from exc
    except (
        OSError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        KeyError,
        TypeError,
        ValueError,
    ) as exc:
        if isinstance(exc, DatabaseBootstrapError):
            raise
        raise DatabaseBootstrapError("invalid database bootstrap") from exc

    for salt, wrapped_key in wrappers:
        try:
            data_key = decrypt_bytes(
                derive_key(password, salt),
                wrapped_key,
                f"owner-key:{record['owner_id']}".encode(),
            )
        except (InvalidTag, ValueError):
            continue
        if len(data_key) != 32:
            raise DatabaseBootstrapError("invalid database key length")
        return record["owner_id"], data_key
    return None


def write_bootstrap(
    path: str | Path,
    *,
    owner_id: str,
    salt: bytes,
    wrapped_key: bytes,
    owner_confirmed: bool,
    credential_kind: Literal["password", "recovery", "unknown"] = "unknown",
    additional_password: dict[str, str] | None = None,
    mfa_policy: Literal["totp", "passkey", "passkey_totp_any", "passkey_totp"] = "totp",
) -> None:
    if credential_kind not in ("password", "recovery", "unknown"):
        raise ValueError("Invalid bootstrap credential kind.")
    if mfa_policy not in ("totp", "passkey", "passkey_totp_any", "passkey_totp"):
        raise ValueError("Invalid MFA policy.")
    record = {
        "format": BOOTSTRAP_FORMAT,
        "version": BOOTSTRAP_VERSION,
        "owner_id": owner_id,
        "owner_confirmed_hint": owner_confirmed,
        "credential_kind": credential_kind,
        "kdf": {
            "name": "Argon2id",
            "time_cost": ARGON2_TIME_COST,
            "memory_kib": ARGON2_MEMORY_KIB,
            "parallelism": ARGON2_PARALLELISM,
        },
        "cipher": "AES-256-GCM",
        "salt": b64encode(salt),
        "wrapped_dek": b64encode(wrapped_key),
        "mfa_policy": mfa_policy,
        "identity_version": IDENTITY_VERSION,
        "crypto_version": CRYPTO_VERSION,
        "backup_format_version": BACKUP_FORMAT_VERSION,
    }
    if additional_password is not None:
        if (
            set(additional_password) != {"salt", "wrapped_dek"}
            or len(b64decode(additional_password["salt"])) != 16
            or len(b64decode(additional_password["wrapped_dek"])) != 60
        ):
            raise ValueError("Invalid additional password wrapper.")
        record["additional_password"] = additional_password
    destination = bootstrap_path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(record, sort_keys=True, separators=(",", ":")).encode("utf-8")
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=destination.name + ".", suffix=".tmp", dir=destination.parent
    )
    try:
        if os.name != "nt":
            os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as target:
            target.write(payload)
            target.flush()
            os.fsync(target.fileno())
        os.replace(temporary_name, destination)
        if os.name != "nt":
            directory_descriptor = os.open(destination.parent, os.O_RDONLY)
            try:
                os.fsync(directory_descriptor)
            finally:
                os.close(directory_descriptor)
    except Exception:
        try:
            os.close(descriptor)
        except OSError:
            pass
        Path(temporary_name).unlink(missing_ok=True)
        raise


def read_bootstrap_status(path: str | Path) -> tuple[bool, bool]:
    record_path = bootstrap_path(path)
    try:
        record = json.loads(record_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return False, False
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise DatabaseBootstrapError("invalid database bootstrap") from exc
    if (
        not isinstance(record, dict)
        or record.get("format") != BOOTSTRAP_FORMAT
        or type(record.get("version")) is not int
        or record["version"] != BOOTSTRAP_VERSION
        or record.get("identity_version", IDENTITY_VERSION) != IDENTITY_VERSION
        or record.get("crypto_version", CRYPTO_VERSION) != CRYPTO_VERSION
        or record.get("backup_format_version", BACKUP_FORMAT_VERSION)
        != BACKUP_FORMAT_VERSION
        or not isinstance(record.get("owner_id"), str)
        or not record["owner_id"]
        or not isinstance(record.get("owner_confirmed_hint"), bool)
        or record.get("kdf")
        != {
            "name": "Argon2id",
            "time_cost": ARGON2_TIME_COST,
            "memory_kib": ARGON2_MEMORY_KIB,
            "parallelism": ARGON2_PARALLELISM,
        }
        or record.get("cipher") != "AES-256-GCM"
    ):
        raise DatabaseBootstrapError("unsupported database bootstrap")
    try:
        salt = b64decode(record["salt"])
        wrapped_key = b64decode(record["wrapped_dek"])
    except (KeyError, TypeError, ValueError) as exc:
        raise DatabaseBootstrapError("invalid database bootstrap") from exc
    if len(salt) != 16 or len(wrapped_key) != 60:
        raise DatabaseBootstrapError("invalid database bootstrap")
    return True, record["owner_confirmed_hint"]


def read_bootstrap_owner_id(path: str | Path) -> str:
    record_path = bootstrap_path(path)
    read_bootstrap_status(path)
    try:
        record = json.loads(record_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise DatabaseBootstrapError("invalid database bootstrap") from exc
    return record["owner_id"]


def read_bootstrap_credential_kind(
    path: str | Path,
) -> Literal["password", "recovery", "unknown"]:
    if not read_bootstrap_status(path)[0]:
        raise DatabaseBootstrapError("database bootstrap is missing")
    try:
        record = json.loads(bootstrap_path(path).read_text(encoding="utf-8"))
        kind = record.get("credential_kind", "unknown")
        if kind not in ("password", "recovery", "unknown"):
            raise DatabaseBootstrapError("invalid bootstrap credential kind")
        return kind
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, AttributeError) as exc:
        raise DatabaseBootstrapError("invalid database bootstrap") from exc


def read_additional_password_wrapper(path: str | Path) -> dict[str, str] | None:
    if not read_bootstrap_status(path)[0]:
        raise DatabaseBootstrapError("database bootstrap is missing")
    try:
        record = json.loads(bootstrap_path(path).read_text(encoding="utf-8"))
        wrapper = record.get("additional_password")
        if wrapper is not None and (
            not isinstance(wrapper, dict)
            or set(wrapper) != {"salt", "wrapped_dek"}
            or len(b64decode(wrapper["salt"])) != 16
            or len(b64decode(wrapper["wrapped_dek"])) != 60
        ):
            raise DatabaseBootstrapError("invalid additional password wrapper")
        return wrapper
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        raise DatabaseBootstrapError("invalid additional password wrapper") from exc


def read_bootstrap_mfa_policy(
    path: str | Path,
) -> Literal["totp", "passkey", "passkey_totp_any", "passkey_totp"]:
    if not read_bootstrap_status(path)[0]:
        raise DatabaseBootstrapError("database bootstrap is missing")
    try:
        record = json.loads(bootstrap_path(path).read_text(encoding="utf-8"))
        policy = record.get("mfa_policy", "totp")
        if policy not in ("totp", "passkey", "passkey_totp_any", "passkey_totp"):
            raise DatabaseBootstrapError("invalid bootstrap MFA policy")
        return policy
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, AttributeError) as exc:
        raise DatabaseBootstrapError("invalid database bootstrap") from exc


def connect(
    path: str | Path,
    key: bytes,
    *,
    create: bool = False,
) -> sqlite.Connection:
    database_path = Path(path)
    exists = database_path.exists() and database_path.stat().st_size > 0
    if exists and has_plaintext_sqlite_header(database_path):
        raise LegacyDatabaseError(
            "Unencrypted legacy database found; explicitly discard this synthetic database."
        )
    if not exists and not create:
        raise FileNotFoundError("Encrypted database does not exist.")
    if len(key) != 32:
        raise ValueError("SQLCipher requires a 256-bit database key.")
    if create:
        database_path.parent.mkdir(parents=True, exist_ok=True)
    database = sqlite.connect(str(database_path), timeout=10)
    try:
        database.execute(f'''PRAGMA key = "x'{key.hex()}'"''')
        version = database.execute("PRAGMA cipher_version").fetchone()
        status = database.execute("PRAGMA cipher_status").fetchone()
        options = {
            row[0] for row in database.execute("PRAGMA compile_options").fetchall()
        }
        if (
            version != ("4.17.0 community",)
            or status != ("1",)
            or not {"TEMP_STORE=2", "TEMP_STORE=3"} & options
        ):
            raise RuntimeError("Pinned SQLCipher build or secure temp settings are unavailable.")
        database.row_factory = sqlite.Row
        database.execute("PRAGMA temp_store = MEMORY")
        database.execute("PRAGMA foreign_keys = ON")
        database.execute("PRAGMA busy_timeout = 10000")
        if exists:
            objects = database.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' "
                "AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
            if not objects:
                raise LegacyDatabaseError("Encrypted database has no supported schema.")
            has_metadata = any(row["name"] == "metadata" for row in objects)
            version_row = None
            if has_metadata:
                version_row = database.execute(
                    "SELECT value FROM metadata WHERE key = 'schema_version'"
                ).fetchone()
            if version_row is None or version_row["value"] != SCHEMA_VERSION:
                raise LegacyDatabaseError(
                    "Database schema is unsupported; explicitly discard this synthetic database."
                )
            version_markers = dict(database.execute(
                "SELECT key, value FROM metadata "
                "WHERE key IN (?, ?, ?)",
                ("identity_version", "crypto_version", "backup_format_version"),
            ))
            for key, expected in (
                ("identity_version", IDENTITY_VERSION),
                ("crypto_version", CRYPTO_VERSION),
                ("backup_format_version", BACKUP_FORMAT_VERSION),
            ):
                if key in version_markers and version_markers[key] != expected:
                    raise LegacyDatabaseError(
                        f"Database {key} is unsupported; explicitly discard "
                        "this synthetic database."
                    )
            coverages = database.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'coverages'"
            ).fetchone()
            if coverages is None:
                raise LegacyDatabaseError("Encrypted database schema is incomplete.")
        return database
    except Exception:
        database.close()
        raise


def initialize(path: str | Path, key: bytes) -> sqlite.Connection:
    database_path = Path(path)
    if database_path.exists() and database_path.stat().st_size > 0:
        raise FileExistsError("Refusing to overwrite an existing database.")
    database = connect(database_path, key, create=True)
    try:
        database.executescript(SCHEMA)
        database.execute(
            "INSERT INTO metadata(key, value) VALUES('schema_version', '1')"
        )
        database.executescript(MIGRATION_002)
        database.execute(
            "UPDATE metadata SET value = ? WHERE key = 'schema_version'",
            (SCHEMA_VERSION,),
        )
        for key, value in (
            ("identity_version", IDENTITY_VERSION),
            ("crypto_version", CRYPTO_VERSION),
            ("backup_format_version", BACKUP_FORMAT_VERSION),
        ):
            database.execute(
                "INSERT OR REPLACE INTO metadata(key, value) VALUES (?, ?)",
                (key, value),
            )
        database.commit()
        verify_integrity(database)
        return database
    except Exception:
        database.close()
        raise


def verify_integrity(database: sqlite.Connection) -> None:
    cipher_results = [
        row[0] for row in database.execute("PRAGMA cipher_integrity_check")
    ]
    if any(result != "ok" for result in cipher_results):
        raise sqlite.DatabaseError("SQLCipher integrity validation failed.")
    if database.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        raise sqlite.DatabaseError("SQLite integrity validation failed.")
    if database.execute("PRAGMA foreign_key_check").fetchone() is not None:
        raise sqlite.DatabaseError("SQLite foreign key validation failed.")


@contextmanager
def connection(path: str | Path, key: bytes) -> Iterator[sqlite.Connection]:
    opened = connect(path, key)
    try:
        yield opened
    finally:
        opened.close()


@contextmanager
def transaction(path: str | Path, key: bytes) -> Iterator[sqlite.Connection]:
    opened = connect(path, key)
    try:
        opened.execute("BEGIN IMMEDIATE")
        yield opened
        opened.commit()
    except Exception:
        opened.rollback()
        raise
    finally:
        opened.close()


__all__ = [
    "BOOTSTRAP_FORMAT",
    "BOOTSTRAP_VERSION",
    "IDENTITY_VERSION",
    "CRYPTO_VERSION",
    "BACKUP_FORMAT_VERSION",
    "DatabaseBootstrapError",
    "LegacyDatabaseError",
    "SCHEMA_VERSION",
    "bootstrap_path",
    "connect",
    "connection",
    "create_database_key_wrapper",
    "has_plaintext_sqlite_header",
    "initialize",
    "read_bootstrap_status",
    "transaction",
    "unlock_database_key",
    "verify_integrity",
    "write_bootstrap",
]
