import copy

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from lifeledger.causal_patient_event import (
    MAX_EVENT_BYTES,
    canonical_event,
    public_device_id,
    sign_event,
    verify_event,
)


@pytest.fixture
def key():
    return Ed25519PrivateKey.from_private_bytes(bytes(range(32)))


@pytest.fixture
def event(key):
    return {
        "version": 1,
        "stream": "synthetic.patient.v1",
        "event_id": "00000000-0000-4000-8000-000000000001",
        "resource_id": "00000000-0000-4000-8000-000000000002",
        "device_id": public_device_id(key),
        "device_epoch": "00000000-0000-4000-8000-000000000003",
        "device_sequence": 1,
        "parents": [],
        "operation": "create",
        "changes": {
            "current_name": "Synthetisch Ä",
            "previous_names": [],
            "birth_date": "2000-01-01",
            "gender": "unknown",
            "telecom": [],
            "addresses": [],
        },
        "synthetic": True,
    }


def test_signed_event_is_canonical_and_signature_covers_every_field(event, key):
    signed = sign_event(event, key)
    reordered = {"signature": signed["signature"], "event": dict(reversed(list(event.items())))}
    assert verify_event(reordered) == canonical_event(event)
    assert b"\\u00c4" in verify_event(signed)
    changed = copy.deepcopy(signed)
    changed["event"]["changes"]["current_name"] = "Andere"
    with pytest.raises(ValueError, match="invalid signature"):
        verify_event(changed)
    with pytest.raises(ValueError, match="device key mismatch"):
        sign_event(event, Ed25519PrivateKey.generate())


def test_signature_uses_stable_v1_test_vector(event, key):
    assert public_device_id(key) == "03a107bff3ce10be1d70dd18e74bc09967e4d6309ba50d5f1ddc8664125531b8"
    signed = sign_event(event, key)
    assert signed["signature"] == (
        "aede5c3aa9fe95636a8818bb6eb1504cb79a39471c4d4fe456ae204d7d630cad"
        "b934a44bb37be2b75494bc7aeee346b7d51b1c6095ba75b0e7a2b26891fa9308"
    )
    assert verify_event(signed) == canonical_event(event)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("synthetic", False),
        ("device_sequence", True),
        ("device_sequence", 2**63),
        ("device_id", "A" * 64),
        ("device_epoch", "00000000-0000-1000-8000-000000000003"),
        ("resource_id", "not-a-uuid"),
        ("version", True),
        ("parents", ["00000000-0000-4000-8000-000000000001"]),
        ("changes", None),
        ("changes", {}),
    ],
)
def test_invalid_event_is_rejected(event, field, value):
    event[field] = value
    with pytest.raises(ValueError):
        canonical_event(event)


def test_update_requires_sorted_unique_parents_and_valid_changes(event):
    event["operation"] = "update"
    event["changes"] = {"gender": "female"}
    first = "00000000-0000-4000-8000-000000000010"
    second = "00000000-0000-4000-8000-000000000011"
    for parents in ([], [first, first], [second, first], ["invalid"]):
        event["parents"] = parents
        with pytest.raises(ValueError):
            canonical_event(event)
    event["parents"] = [first, second]
    assert canonical_event(event)


def test_tombstone_cannot_carry_changes(event):
    event["operation"] = "tombstone"
    event["parents"] = ["00000000-0000-4000-8000-000000000010"]
    with pytest.raises(ValueError, match="invalid tombstone"):
        canonical_event(event)
    event["changes"] = {}
    assert canonical_event(event)


def test_event_rejects_non_unicode_and_excessive_size(event):
    event["changes"]["current_name"] = "\ud800"
    with pytest.raises(ValueError, match="invalid event encoding"):
        canonical_event(event)
    event["changes"]["current_name"] = "name"
    event["changes"]["addresses"] = [{"line": ["x" * MAX_EVENT_BYTES]}]
    with pytest.raises(ValueError, match="event too large"):
        canonical_event(event)
