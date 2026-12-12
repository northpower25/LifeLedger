import hashlib
import io
import json
import os
import uuid
from dataclasses import replace
import base64

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from lifeledger.document_blobs import (
    MAX_DOCUMENT_BYTES,
    BlobIntegrityError,
    blob_path,
    export_transfer_blob,
    import_transfer_blob,
    read_blob,
    verify_blob,
    write_blob,
)
from lifeledger.document_transfer_event import KIND, canonical_event, public_id, sign, verify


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
    del content
    objects, recipient = tmp_path / "objects", tmp_path / "recipient"
    transfer = export_transfer_blob(tmp_path, key, identifier, objects)
    recipient_key = os.urandom(32)
    recipient_id, recipient_digest = import_transfer_blob(
        blob_path(objects, transfer.object_id), transfer, recipient, recipient_key,
    )
    assert recipient_digest == digest
    assert verify_blob(recipient, recipient_key, recipient_id) == (MAX_DOCUMENT_BYTES, digest)


def test_transfer_blob_round_trip_between_distinct_local_keys(tmp_path):
    source, objects, destination = (tmp_path / name for name in ("source", "objects", "destination"))
    source_key, destination_key = os.urandom(32), os.urandom(32)
    content = b"synthetic transfer marker" * 100_000
    identifier, digest = write_blob(source, source_key, io.BytesIO(content), len(content))
    transfer = export_transfer_blob(source, source_key, identifier, objects)
    transport_path = blob_path(objects, transfer.object_id)

    assert transfer.sha256 == digest
    assert str(transfer.key) not in repr(transfer)
    assert b"synthetic transfer marker" not in transport_path.read_bytes()
    local_id, local_digest = import_transfer_blob(transport_path, transfer, destination, destination_key)
    assert local_digest == digest
    assert read_blob(destination, destination_key, local_id) == content
    with pytest.raises(BlobIntegrityError):
        read_blob(destination, source_key, local_id)


def test_document_transport_envelope_rejects_tampering():
    identity = Ed25519PrivateKey.generate()
    content = b"synthetic"
    document_id, patient_id = str(uuid.uuid4()), str(uuid.uuid4())
    digest = hashlib.sha256(content).digest()
    envelope = sign({
        "version": 1, "kind": KIND, "event_id": str(uuid.uuid4()),
        "device_id": public_id(identity), "device_epoch": str(uuid.uuid4()),
        "document_id": document_id, "patient_id": patient_id,
        "resource": {
            "resourceType": "DocumentReference", "id": document_id, "status": "current",
            "subject": {"reference": f"Patient/{patient_id}"}, "content": [{"attachment": {
                "contentType": "text/plain", "size": len(content),
                "hash": base64.b64encode(digest).decode(),
            }}], "extension": [
                {"url": "urn:lifeledger:synthetic-data", "valueBoolean": True},
            ],
        },
        "object_id": str(uuid.uuid4()), "size": len(content), "sha256": hashlib.sha256(content).hexdigest(),
        "transfer_key": base64.b64encode(os.urandom(32)).decode(),
        "ciphertext": base64.b64encode(os.urandom(len(content) + 61)).decode(),
        "synthetic": True,
    }, identity)
    event = envelope["event"]
    assert canonical_event(event) == canonical_event(verify(envelope))
    altered = json.loads(json.dumps(envelope))
    altered["event"]["resource"]["content"][0]["attachment"]["title"] = "tampered"
    with pytest.raises(ValueError, match="signature"):
        verify(altered)


@pytest.mark.parametrize("failure", ["key", "ciphertext", "tag", "truncated", "object_id", "digest"])
def test_invalid_transfer_leaves_no_local_blob(tmp_path, failure):
    source, objects, destination = (tmp_path / name for name in ("source", "objects", "destination"))
    key = os.urandom(32)
    identifier, _ = write_blob(source, key, io.BytesIO(b"document"), 8)
    transfer = export_transfer_blob(source, key, identifier, objects)
    path = blob_path(objects, transfer.object_id)
    if failure == "key":
        transfer = replace(transfer, key=os.urandom(32))
    elif failure == "object_id":
        transfer = replace(transfer, object_id=str(uuid.uuid4()))
    elif failure == "digest":
        transfer = replace(transfer, sha256="0" * 64)
    else:
        data = bytearray(path.read_bytes())
        if failure == "truncated":
            data.pop()
        else:
            data[-17 if failure == "ciphertext" else -1] ^= 1
        path.write_bytes(data)
    with pytest.raises(BlobIntegrityError):
        import_transfer_blob(path, transfer, destination, os.urandom(32))
    assert not destination.exists() or list(destination.iterdir()) == []


def test_export_rejects_modified_local_blob_and_removes_partial_output(tmp_path):
    source, objects = tmp_path / "source", tmp_path / "objects"
    key = os.urandom(32)
    identifier, _ = write_blob(source, key, io.BytesIO(b"document"), 8)
    path = blob_path(source, identifier)
    data = bytearray(path.read_bytes())
    data[-1] ^= 1
    path.write_bytes(data)
    with pytest.raises(BlobIntegrityError):
        export_transfer_blob(source, key, identifier, objects)
    assert list(objects.iterdir()) == []
