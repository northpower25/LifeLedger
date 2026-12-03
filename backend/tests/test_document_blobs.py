import hashlib
import io
import os
import uuid

import pytest

from lifeledger.document_blobs import (
    MAX_DOCUMENT_BYTES,
    BlobIntegrityError,
    blob_path,
    read_blob,
    verify_blob,
    write_blob,
)


def test_blob_round_trip_encrypts_content_and_uses_opaque_name(tmp_path):
    key = os.urandom(32)
    content = b"synthetic document marker" * 100_000
    identifier, digest = write_blob(tmp_path, key, io.BytesIO(content), len(content))
    path = blob_path(tmp_path, identifier)
    assert str(uuid.UUID(identifier)) == identifier
    assert b"synthetic document marker" not in path.read_bytes()
    assert digest == hashlib.sha256(content).hexdigest()
    assert read_blob(tmp_path, key, identifier) == content
    assert verify_blob(tmp_path, key, identifier) == (len(content), digest)


def test_blob_rejects_tampering_wrong_key_missing_and_wrong_identity(tmp_path):
    key = os.urandom(32)
    identifier, _ = write_blob(tmp_path, key, io.BytesIO(b"synthetic"), 9)
    path = blob_path(tmp_path, identifier)
    with pytest.raises(BlobIntegrityError):
        read_blob(tmp_path, os.urandom(32), identifier)
    other_id = str(uuid.uuid4())
    blob_path(tmp_path, other_id).write_bytes(path.read_bytes())
    with pytest.raises(BlobIntegrityError):
        read_blob(tmp_path, key, other_id)
    data = bytearray(path.read_bytes())
    data[-17] ^= 1
    path.write_bytes(data)
    with pytest.raises(BlobIntegrityError):
        read_blob(tmp_path, key, identifier)
    path.unlink()
    with pytest.raises(BlobIntegrityError):
        read_blob(tmp_path, key, identifier)
    with pytest.raises(ValueError):
        blob_path(tmp_path, "../not-a-uuid")


@pytest.mark.parametrize("data,size", [(b"abc", 4), (b"abc", 2), (b"", 0)])
def test_failed_writes_do_not_leave_blob(tmp_path, data, size):
    with pytest.raises(ValueError):
        write_blob(tmp_path, os.urandom(32), io.BytesIO(data), size)
    assert list(tmp_path.iterdir()) == []


def test_document_size_limit_is_checked_before_read(tmp_path):
    class Unreadable:
        def read(self, size):
            raise AssertionError("Oversized content must not be read.")

    with pytest.raises(ValueError):
        write_blob(tmp_path, os.urandom(32), Unreadable(), MAX_DOCUMENT_BYTES + 1)


def test_document_at_100_mib_limit(tmp_path):
    class SyntheticInput:
        remaining = MAX_DOCUMENT_BYTES

        def read(self, size):
            count = min(self.remaining, size)
            self.remaining -= count
            return b"x" * count

    key = os.urandom(32)
    identifier, digest = write_blob(tmp_path, key, SyntheticInput(), MAX_DOCUMENT_BYTES)
    content = read_blob(tmp_path, key, identifier)
    assert len(content) == MAX_DOCUMENT_BYTES
    assert hashlib.sha256(content).hexdigest() == digest
    assert verify_blob(tmp_path, key, identifier) == (MAX_DOCUMENT_BYTES, digest)
