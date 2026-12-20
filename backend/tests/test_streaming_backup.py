import base64
import hashlib
import io
import os
import sqlite3
import uuid

import pytest
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from lifeledger.document_blobs import blob_path, read_blob, write_blob
from lifeledger.crypto import encrypt_json
from lifeledger.database import initialize
from lifeledger.streaming_backup import (
    BackupIntegrityError,
    LOCAL_BLOB_URL_PREFIX,
    create_backup_file,
    open_backup_file,
    open_verified_backup_file,
    verify_backup_blob_set,
)
import lifeledger.streaming_backup as backup_module


pytestmark = pytest.mark.backup_restore
PASSPHRASE = "synthetic-backup-passphrase"


def test_streaming_archive_round_trip_and_no_overwrite(tmp_path):
    key = os.urandom(32)
    blob_dir = tmp_path / "source"
    content = b"synthetic attachment" * 100_000
    identifier, _ = write_blob(blob_dir, key, io.BytesIO(content), len(content))
    database = tmp_path / "database"
    database.write_bytes(os.urandom(8192))
    backup = tmp_path / "backup.llbackup"
    create_backup_file(
        backup, PASSPHRASE, key, database, {identifier: blob_path(blob_dir, identifier)}
    )
    assert b"synthetic attachment" not in backup.read_bytes()
    with open_backup_file(backup, PASSPHRASE) as (restored, blobs, restored_key):
        assert restored.read_bytes() == database.read_bytes()
        assert restored_key == key
        assert set(blobs) == {identifier}
        assert read_blob(blobs[identifier].parent, key, identifier) == content
        staged = restored.parent
    assert not staged.exists()
    with pytest.raises(FileExistsError):
        create_backup_file(backup, PASSPHRASE, key, database, {})


def test_recovery_wrapper_opens_same_backup_independently_of_passphrase(tmp_path):
    key = os.urandom(32)
    secret = os.urandom(32)
    database = tmp_path / "database"
    database.write_bytes(os.urandom(8192))
    backup = tmp_path / "backup"
    create_backup_file(backup, PASSPHRASE, key, database, {}, recovery_secret=secret)

    for credential in ({"passphrase": PASSPHRASE}, {"recovery_secret": secret}):
        with open_backup_file(backup, **credential) as (restored, blobs, restored_key):
            assert restored.read_bytes() == database.read_bytes()
            assert blobs == {}
            assert restored_key == key
    with pytest.raises(BackupIntegrityError):
        with open_backup_file(backup, recovery_secret=os.urandom(32)):
            pytest.fail("A wrong recovery secret must not open the backup.")
    with pytest.raises(BackupIntegrityError):
        with open_backup_file(backup, PASSPHRASE, recovery_secret=secret):
            pytest.fail("Ambiguous credentials must be rejected.")


def test_verified_recovery_secret_checks_database_integrity(tmp_path):
    key = os.urandom(32)
    secret = os.urandom(32)
    database_path = tmp_path / "source.sqlite3"
    database = initialize(database_path, key)
    try:
        owner_id = str(uuid.uuid4())
        database.execute(
            "INSERT INTO identity_owner VALUES (?, ?, ?, ?, ?, 1, NULL)",
            (owner_id, "synthetic", b"salt", b"wrapped", b"totp"),
        )
        database.commit()
    finally:
        database.close()
    backup = tmp_path / "backup"
    create_backup_file(backup, PASSPHRASE, key, database_path, {}, recovery_secret=secret)

    for credential in ({"passphrase": PASSPHRASE}, {"recovery_secret": secret}):
        with open_verified_backup_file(backup, **credential) as (restored, blobs, opened_key):
            assert opened_key == key
            assert blobs == {}
            assert restored.execute("SELECT owner_id FROM identity_owner").fetchone()[0] == owner_id
    with pytest.raises(BackupIntegrityError):
        with open_verified_backup_file(backup, recovery_secret=os.urandom(32)):
            pytest.fail("A wrong recovery secret must not open the verified backup.")

    broken_path = tmp_path / "incomplete.sqlite3"
    broken = initialize(broken_path, key)
    broken.close()
    broken_backup = tmp_path / "incomplete"
    create_backup_file(broken_backup, PASSPHRASE, key, broken_path, {}, recovery_secret=secret)
    with pytest.raises(BackupIntegrityError):
        with open_verified_backup_file(broken_backup, recovery_secret=secret):
            pytest.fail("Recovery must not bypass database validation.")


def test_recovery_wrapper_is_authenticated_even_when_using_passphrase(tmp_path):
    database = tmp_path / "database"
    database.write_bytes(os.urandom(8192))
    backup = tmp_path / "backup"
    create_backup_file(backup, PASSPHRASE, os.urandom(32), database, {}, recovery_secret=os.urandom(32))
    with backup.open("r+b") as output:
        output.seek(backup_module._HEADER_SIZE)
        first = output.read(1)
        output.seek(backup_module._HEADER_SIZE)
        output.write(bytes([first[0] ^ 1]))
    with pytest.raises(BackupIntegrityError):
        with open_backup_file(backup, PASSPHRASE):
            pytest.fail("A tampered recovery wrapper must fail authentication.")


def test_passphrase_wrapper_is_authenticated_even_when_using_recovery(tmp_path):
    database = tmp_path / "database"
    database.write_bytes(os.urandom(8192))
    backup = tmp_path / "backup"
    secret = os.urandom(32)
    create_backup_file(backup, PASSPHRASE, os.urandom(32), database, {}, recovery_secret=secret)
    with backup.open("r+b") as output:
        output.seek(backup_module._PREFIX.size)
        first = output.read(1)
        output.seek(backup_module._PREFIX.size)
        output.write(bytes([first[0] ^ 1]))
    with pytest.raises(BackupIntegrityError):
        with open_backup_file(backup, recovery_secret=secret):
            pytest.fail("A tampered passphrase wrapper must fail authentication.")


def test_old_backup_rejects_recovery_secret_and_invalid_secrets(tmp_path):
    database = tmp_path / "database"
    database.write_bytes(os.urandom(8192))
    backup = tmp_path / "backup"
    create_backup_file(backup, PASSPHRASE, os.urandom(32), database, {})
    with pytest.raises(BackupIntegrityError):
        with open_backup_file(backup, recovery_secret=os.urandom(32)):
            pytest.fail("A v3 backup has no recovery wrapper.")
    with pytest.raises(ValueError):
        create_backup_file(tmp_path / "invalid", PASSPHRASE, os.urandom(32), database, {}, recovery_secret=b"short")


def test_streaming_archive_rejects_wrong_passphrase_and_tampering(tmp_path, monkeypatch):
    key = os.urandom(32)
    database = tmp_path / "database"
    database.write_bytes(os.urandom(8192))
    backup = tmp_path / "backup"
    create_backup_file(backup, PASSPHRASE, key, database, {})
    with pytest.raises(BackupIntegrityError):
        with open_backup_file(backup, "wrong-synthetic-passphrase"):
            pytest.fail("Wrong passphrase must not open the backup.")
    with backup.open("r+b") as output:
        output.seek(-1, os.SEEK_END)
        byte = output.read(1)
        output.seek(-1, os.SEEK_END)
        output.write(bytes([byte[0] ^ 1]))

    def reject_extraction(*args):
        raise AssertionError("An unauthenticated backup must not be extracted.")

    monkeypatch.setattr(backup_module, "_extract_stream", reject_extraction)
    with pytest.raises(BackupIntegrityError):
        with open_backup_file(backup, PASSPHRASE):
            pytest.fail("Tampered backup must not be exposed.")


def test_failed_backup_is_removed(tmp_path):
    destination = tmp_path / "backup"
    with pytest.raises(FileNotFoundError):
        create_backup_file(
            destination, PASSPHRASE, os.urandom(32), tmp_path / "missing", {}
        )
    assert not destination.exists()


def test_backup_rejects_truncated_file(tmp_path):
    database = tmp_path / "database"
    database.write_bytes(os.urandom(8192))
    destination = tmp_path / "backup"
    create_backup_file(destination, PASSPHRASE, os.urandom(32), database, {})
    with destination.open("r+b") as output:
        output.truncate(destination.stat().st_size - 100)
    with pytest.raises(BackupIntegrityError):
        with open_backup_file(destination, PASSPHRASE):
            pytest.fail("A truncated backup must not be exposed.")


def test_backup_size_limit_includes_container_overhead(tmp_path, monkeypatch):
    database = tmp_path / "database"
    database.write_bytes(os.urandom(8192))
    destination = tmp_path / "backup"
    monkeypatch.setattr(backup_module, "MAX_BACKUP_BYTES", 8192)
    with pytest.raises(ValueError, match="size"):
        create_backup_file(destination, PASSPHRASE, os.urandom(32), database, {})
    assert not destination.exists()


def test_ten_gib_limit_accounts_for_authentication_tag():
    encryptor = Cipher(algorithms.AES(os.urandom(32)), modes.GCM(os.urandom(12))).encryptor()
    writer = backup_module._EncryptWriter(
        io.BytesIO(), encryptor, backup_module.MAX_BACKUP_BYTES - 17
    )
    assert writer.write(b"x") == 1
    with pytest.raises(ValueError, match="size"):
        writer.write(b"x")


def test_backup_blob_set_requires_exact_authenticated_database_references(tmp_path):
    key = os.urandom(32)
    content = b"synthetic attachment"
    identifier, _ = write_blob(tmp_path, key, io.BytesIO(content), len(content))
    blob = blob_path(tmp_path, identifier)
    document_id = str(uuid.uuid4())
    attachment = {
        "url": LOCAL_BLOB_URL_PREFIX + identifier,
        "size": len(content),
        "hash": base64.b64encode(hashlib.sha256(content).digest()).decode(),
    }
    db = sqlite3.connect(":memory:")
    try:
        db.execute("CREATE TABLE document_references(resource_id TEXT, payload BLOB)")

        def set_attachment(value):
            payload = encrypt_json(
                key,
                {"resource": {"content": [{"attachment": value}]}},
                f"document_references:{document_id}".encode(),
            )
            db.execute("DELETE FROM document_references")
            db.execute("INSERT INTO document_references VALUES (?, ?)", (document_id, payload))

        set_attachment(attachment)
        verify_backup_blob_set(db, key, {identifier: blob})
        with pytest.raises(BackupIntegrityError):
            verify_backup_blob_set(db, key, {})
        other = str(uuid.uuid4())
        with pytest.raises(BackupIntegrityError):
            verify_backup_blob_set(db, key, {identifier: blob, other: blob})
        set_attachment({**attachment, "size": len(content) + 1})
        with pytest.raises(BackupIntegrityError):
            verify_backup_blob_set(db, key, {identifier: blob})
        set_attachment({**attachment, "data": base64.b64encode(content).decode()})
        with pytest.raises(BackupIntegrityError):
            verify_backup_blob_set(db, key, {identifier: blob})
        set_attachment(attachment)
        raw = bytearray(blob.read_bytes())
        raw[-1] ^= 1
        blob.write_bytes(raw)
        with pytest.raises(BackupIntegrityError):
            verify_backup_blob_set(db, key, {identifier: blob})
    finally:
        db.close()


def test_verified_backup_requires_complete_database_and_blob_set(tmp_path):
    key = os.urandom(32)
    content = b"synthetic pdf"
    identifier, _ = write_blob(tmp_path, key, io.BytesIO(content), len(content))
    blob = blob_path(tmp_path, identifier)
    document_id = str(uuid.uuid4())
    patient_id = str(uuid.uuid4())
    owner_id = str(uuid.uuid4())
    database_path = tmp_path / "source.sqlite3"
    db = initialize(database_path, key)
    try:
        db.execute(
            "INSERT INTO identity_owner VALUES (?, ?, ?, ?, ?, 1, NULL)",
            (owner_id, "synthetic", b"salt", b"wrapped", b"totp"),
        )
        db.execute(
            "INSERT INTO patients VALUES (?, ?, ?, ?)",
            (patient_id, owner_id, "now", b"encrypted"),
        )
        payload = encrypt_json(
            key,
            {"resource": {"content": [{"attachment": {
                "url": LOCAL_BLOB_URL_PREFIX + identifier,
                "size": len(content),
                "hash": base64.b64encode(hashlib.sha256(content).digest()).decode(),
            }}]}},
            f"document_references:{document_id}".encode(),
        )
        db.execute(
            "INSERT INTO document_references VALUES (?, ?, ?, ?, ?)",
            (document_id, owner_id, patient_id, "now", payload),
        )
        db.commit()
    finally:
        db.close()
    complete = tmp_path / "complete.llbackup"
    create_backup_file(complete, PASSPHRASE, key, database_path, {identifier: blob})
    with open_verified_backup_file(complete, PASSPHRASE) as (restored, blobs, restored_key):
        assert restored_key == key
        assert restored.execute("SELECT COUNT(*) FROM document_references").fetchone()[0] == 1
        assert read_blob(blobs[identifier].parent, key, identifier) == content
    missing = tmp_path / "missing.llbackup"
    create_backup_file(missing, PASSPHRASE, key, database_path, {})
    with pytest.raises(BackupIntegrityError):
        with open_verified_backup_file(missing, PASSPHRASE):
            pytest.fail("A backup missing a referenced document must fail.")
