"""SQLite schema and transaction helpers. Sensitive payloads are AEAD encrypted."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

SCHEMA_VERSION = "2"
SCHEMA = (Path(__file__).with_name("schema.sql")).read_text(encoding="utf-8")
MIGRATION_002 = (
    Path(__file__).with_name("migrations") / "002_sprint02_migration.sql"
).read_text(encoding="utf-8")


def connect(path: str | Path) -> sqlite3.Connection:
    database_path = Path(path)
    database_path.parent.mkdir(parents=True, exist_ok=True)
    existed = database_path.exists() and database_path.stat().st_size > 0
    connection = sqlite3.connect(database_path, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 10000")
    if existed:
        objects = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' "
            "AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
        if objects:
            has_metadata = any(row["name"] == "metadata" for row in objects)
            version = None
            if has_metadata:
                try:
                    row = connection.execute(
                        "SELECT value FROM metadata WHERE key = 'schema_version'"
                    ).fetchone()
                    version = row["value"] if row is not None else None
                except sqlite3.Error:
                    version = None
            if version != SCHEMA_VERSION:
                connection.close()
                if version == "1":
                    raise RuntimeError(
                        "Schema v1 data is unsupported; explicitly discard the "
                        "synthetic development database and create a fresh v2 database."
                    )
                raise RuntimeError("Database schema is missing or unsupported.")
    connection.executescript(SCHEMA)
    connection.execute(
        "INSERT OR IGNORE INTO metadata(key, value) VALUES('schema_version', '1')"
    )
    version = connection.execute(
        "SELECT value FROM metadata WHERE key = 'schema_version'"
    ).fetchone()["value"]
    if version == "1":
        connection.executescript(MIGRATION_002)
        connection.execute(
            "UPDATE metadata SET value = ? WHERE key = 'schema_version'",
            (SCHEMA_VERSION,),
        )
    elif version != SCHEMA_VERSION:
        connection.close()
        raise RuntimeError(f"Unsupported database schema version: {version}")
    coverage_table = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'coverages'"
    ).fetchone()
    if coverage_table is None:
        connection.close()
        raise RuntimeError("Schema v2 is incomplete: coverages table is missing.")
    connection.commit()
    return connection


@contextmanager
def connection(path: str | Path) -> Iterator[sqlite3.Connection]:
    opened = connect(path)
    try:
        yield opened
    finally:
        opened.close()


@contextmanager
def transaction(path: str | Path) -> Iterator[sqlite3.Connection]:
    connection = connect(path)
    try:
        connection.execute("BEGIN IMMEDIATE")
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
