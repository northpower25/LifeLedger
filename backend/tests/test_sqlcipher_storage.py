import os
from pathlib import Path

import pytest

from lifeledger.database import connect, initialize, verify_integrity
from lifeledger.sqlcipher_driver import sqlite


pytestmark = pytest.mark.sqlcipher
MARKER = b"SYNTHETIC-SQLCIPHER-ARTIFACT-MARKER-" * 64


@pytest.mark.parametrize("journal_mode", ["WAL", "DELETE"])
def test_database_journals_and_temporary_storage_do_not_contain_marker(
    tmp_path, journal_mode
):
    database = tmp_path / "synthetic.sqlite3"
    key = os.urandom(32)
    db = initialize(database, key)
    try:
        assert db.execute(f"PRAGMA journal_mode={journal_mode}").fetchone()[0].upper() == journal_mode
        assert db.execute("PRAGMA temp_store").fetchone()[0] == 2
        db.execute("CREATE TABLE artifact_probe(value BLOB)")
        db.execute("CREATE TEMP TABLE temp_probe(value BLOB)")
        db.execute("INSERT INTO temp_probe VALUES (?)", (MARKER,))
        db.commit()
        db.execute("BEGIN IMMEDIATE")
        db.execute("INSERT INTO artifact_probe VALUES (?)", (MARKER,))
        if journal_mode == "WAL":
            db.commit()
        expected = Path(f"{database}-wal" if journal_mode == "WAL" else f"{database}-journal")
        assert expected.exists()
        for path in tmp_path.iterdir():
            if path.is_file():
                assert MARKER not in path.read_bytes(), path.name
        assert not database.read_bytes().startswith(b"SQLite format 3\x00")
    finally:
        db.close()
        for path in tmp_path.iterdir():
            if path.is_file():
                assert MARKER not in path.read_bytes(), path.name
        assert not Path(f"{database}-wal").exists()
        assert not Path(f"{database}-shm").exists()
        assert not Path(f"{database}-journal").exists()


def test_product_database_rejects_wrong_key_and_tampered_page(tmp_path):
    database = tmp_path / "synthetic.sqlite3"
    key = os.urandom(32)
    db = initialize(database, key)
    try:
        db.execute("CREATE TABLE cipher_probe(value BLOB)")
        db.execute("INSERT INTO cipher_probe VALUES (?)", (MARKER,))
        db.commit()
        verify_integrity(db)
    finally:
        db.close()

    with pytest.raises(sqlite.DatabaseError):
        connect(database, os.urandom(32))

    with database.open("r+b") as output:
        output.seek(-100, os.SEEK_END)
        byte = output.read(1)
        output.seek(-1, os.SEEK_CUR)
        output.write(bytes([byte[0] ^ 1]))
    with pytest.raises(sqlite.DatabaseError):
        db = connect(database, key)
        try:
            verify_integrity(db)
        finally:
            db.close()


def test_failed_transaction_has_no_plaintext_or_residual_journal_artifacts(tmp_path):
    database = tmp_path / "synthetic-failure.sqlite3"
    key = os.urandom(32)
    db = initialize(database, key)
    db.execute("CREATE TABLE rollback_probe(value BLOB)")
    db.commit()
    try:
        db.execute("BEGIN IMMEDIATE")
        db.execute("INSERT INTO rollback_probe VALUES (?)", (MARKER,))
        db.rollback()
    finally:
        db.close()

    for path in tmp_path.iterdir():
        assert not path.is_file() or MARKER not in path.read_bytes(), path.name
    assert not Path(f"{database}-journal").exists()
    assert not Path(f"{database}-wal").exists()
    assert not Path(f"{database}-shm").exists()
