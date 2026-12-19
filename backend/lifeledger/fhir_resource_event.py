"""Signed live transport for non-patient FHIR resources."""

from __future__ import annotations

import json
import re
import uuid
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

KIND = "lifeledger.fhir.resource.v1"
DOMAIN = b"LifeLedger FHIR resource transfer v1\x00"
KEY = re.compile(r"^[0-9a-f]{64}$")
SIGNATURE = re.compile(r"^[0-9a-f]{128}$")
FIELDS = {
    "version", "kind", "event_id", "device_id", "device_epoch",
    "resource_type", "resource_id", "patient_id", "created_at",
    "operation", "resource", "synthetic",
}


def _uuid(value: Any) -> bool:
    try:
        parsed = uuid.UUID(value)
    except (ValueError, TypeError, AttributeError):
        return False
    return parsed.version == 4 and str(parsed) == value


def canonical(event: Any) -> bytes:
    if not isinstance(event, dict) or set(event) != FIELDS:
        raise ValueError("invalid resource event")
    if (
        event["version"] != 1
        or event["kind"] != KIND
        or event["synthetic"] is not True
        or not _uuid(event["event_id"])
        or not _uuid(event["device_epoch"])
        or not _uuid(event["resource_id"])
        or event["patient_id"] is not None and not _uuid(event["patient_id"])
        or not isinstance(event["device_id"], str)
        or not KEY.fullmatch(event["device_id"])
        or event["resource_type"] not in {
            "Coverage", "MedicationStatement", "Patient", "DocumentReference"
        }
        or event["operation"] not in {"upsert", "tombstone"}
        or not isinstance(event["created_at"], str)
        or len(event["created_at"]) > 64
        or not isinstance(event["resource"], dict)
        and event["operation"] != "tombstone"
    ):
        raise ValueError("invalid resource event fields")
    resource = event["resource"]
    if event["operation"] == "upsert" and (
        resource.get("resourceType") != event["resource_type"]
        or resource.get("id") != event["resource_id"]
    ):
        raise ValueError("invalid resource payload")
    return json.dumps(
        event, ensure_ascii=True, sort_keys=True, separators=(",", ":"),
        allow_nan=False,
    ).encode("ascii")


def sign(event: dict[str, Any], private_key: Ed25519PrivateKey) -> dict[str, Any]:
    public = private_key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    ).hex()
    if event.get("device_id") != public:
        raise ValueError("device key mismatch")
    encoded = canonical(event)
    return {
        "event": json.loads(encoded),
        "signature": private_key.sign(DOMAIN + encoded).hex(),
    }


def verify(envelope: Any) -> dict[str, Any]:
    if not isinstance(envelope, dict) or set(envelope) != {"event", "signature"}:
        raise ValueError("invalid resource envelope")
    if (
        not isinstance(envelope["signature"], str)
        or not SIGNATURE.fullmatch(envelope["signature"])
    ):
        raise ValueError("invalid resource signature")
    encoded = canonical(envelope["event"])
    try:
        Ed25519PublicKey.from_public_bytes(
            bytes.fromhex(envelope["event"]["device_id"])
        ).verify(bytes.fromhex(envelope["signature"]), DOMAIN + encoded)
    except InvalidSignature as exc:
        raise ValueError("invalid resource signature") from exc
    return envelope["event"]
