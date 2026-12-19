"""Signed, replay-resistant own-device management messages."""

from __future__ import annotations

import json
import re
import uuid
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

DOMAIN = b"LifeLedger own-device management v1\x00"
KEY = re.compile(r"^[0-9a-f]{64}$")
HASH = re.compile(r"^[0-9a-f]{64}$")
SIGNATURE = re.compile(r"^[0-9a-f]{128}$")
ENROLLMENT = "lifeledger.device.enrolled.v1"
REVOCATION = "lifeledger.device.revoked.v1"
RESTORATION = "lifeledger.device.restored.v1"
CAPABILITY = "lifeledger.device.capabilities.v1"
IMPORT_MANIFEST = "lifeledger.sync.import-manifest.v1"
IMPORT_DECISION = "lifeledger.sync.import-decision.v1"
IMPORT_REQUEST = "lifeledger.sync.import-request.v1"
IMPORT_RESOURCE = "lifeledger.sync.import-resource.v1"
KINDS = {
    ENROLLMENT, REVOCATION, RESTORATION, CAPABILITY, IMPORT_MANIFEST, IMPORT_DECISION,
    IMPORT_REQUEST, IMPORT_RESOURCE,
}
FIELDS = {
    "version", "kind", "event_id", "device_id", "device_epoch", "sequence",
    "previous_hash", "created_at", "payload",
}


def _uuid(value: Any) -> bool:
    try:
        parsed = uuid.UUID(value)
    except (ValueError, TypeError, AttributeError):
        return False
    return parsed.version == 4 and str(parsed) == value


def canonical(event: Any) -> bytes:
    if not isinstance(event, dict) or set(event) != FIELDS:
        raise ValueError("invalid management event")
    if event["version"] != 1 or event["kind"] not in KINDS:
        raise ValueError("unsupported management event")
    if (
        not _uuid(event["event_id"])
        or not _uuid(event["device_epoch"])
        or not isinstance(event["device_id"], str)
        or not KEY.fullmatch(event["device_id"])
        or type(event["sequence"]) is not int
        or event["sequence"] < 1
        or not isinstance(event["previous_hash"], str)
        or not HASH.fullmatch(event["previous_hash"])
        or not isinstance(event["created_at"], str)
        or len(event["created_at"]) > 64
        or not isinstance(event["payload"], dict)
    ):
        raise ValueError("invalid management event fields")
    payload = event["payload"]
    kind = event["kind"]
    if kind == ENROLLMENT:
        required = {"target_device_id", "target_device_epoch", "label"}
        optional = {"pairing_nonce"}
        if (
            not set(payload).issuperset(required)
            or not set(payload).issubset(required | optional)
            or not KEY.fullmatch(payload["target_device_id"]) or not _uuid(
            payload["target_device_epoch"]
            )
            or not isinstance(payload["label"], str)
            or not payload["label"].strip()
            or payload.get("pairing_nonce") is not None
            and (
                not isinstance(payload["pairing_nonce"], str)
                or not re.fullmatch(r"[0-9a-f]{32}", payload["pairing_nonce"])
            )
        ):
            raise ValueError("invalid enrollment payload")
    elif kind in {REVOCATION, RESTORATION}:
        if set(payload) != {"target_device_id", "target_device_epoch", "reason"}:
            raise ValueError("invalid revocation payload")
        if (
            not KEY.fullmatch(payload["target_device_id"])
            or not _uuid(payload["target_device_epoch"])
            or not isinstance(payload["reason"], str)
            or len(payload["reason"]) > 256
        ):
            raise ValueError("invalid revocation payload")
    elif kind == CAPABILITY:
        required = {"app_version", "protocol_min", "protocol_max", "features", "observed_at"}
        if set(payload) != required or not all(
            isinstance(payload[key], str) for key in ("app_version", "observed_at")
        ) or not all(type(payload[key]) is int for key in ("protocol_min", "protocol_max")):
            raise ValueError("invalid capability payload")
        if (
            payload["protocol_min"] < 0
            or payload["protocol_max"] < payload["protocol_min"]
            or not isinstance(payload["features"], list)
            or not all(isinstance(item, str) for item in payload["features"])
        ):
            raise ValueError("invalid capability payload")
    elif kind == IMPORT_MANIFEST:
        required = {"patient_event_count", "patient_total_bytes", "document_count",
                    "document_total_bytes", "root_event_ids",
                    "target_device_id", "target_device_epoch"}
        optional = {"authorized_event_ids"}
        if (
            not set(payload).issuperset(required)
            or not set(payload).issubset(required | optional)
            or not KEY.fullmatch(payload["target_device_id"])
            or not _uuid(payload["target_device_epoch"])
            or not all(
                type(payload[key]) is int and payload[key] >= 0
                for key in required - {
                    "root_event_ids", "target_device_id", "target_device_epoch"
                }
            )
            or not isinstance(payload["root_event_ids"], list)
            or not all(_uuid(item) for item in payload["root_event_ids"])
            or not isinstance(payload.get("authorized_event_ids", []), list)
            or not all(
                _uuid(item) for item in payload.get("authorized_event_ids", [])
            )
        ):
            raise ValueError("invalid import manifest payload")
    elif kind == IMPORT_DECISION:
        required = {"manifest_id", "mode"}
        if (
            set(payload) != required
            or not _uuid(payload["manifest_id"])
            or payload["mode"] not in {"FULL", "NEW_ONLY"}
        ):
            raise ValueError("invalid import decision payload")
    elif kind == IMPORT_REQUEST:
        if set(payload) != {
            "manifest_id", "source_device_id", "source_device_epoch"
        } or not _uuid(payload["manifest_id"]) or not KEY.fullmatch(
            payload["source_device_id"]
        ) or not _uuid(payload["source_device_epoch"]):
            raise ValueError("invalid import request payload")
    elif kind == IMPORT_RESOURCE:
        required = {
            "manifest_id", "target_device_id", "target_device_epoch",
            "resource_type", "resource_id", "patient_id", "resource",
        }
        if (
            not set(payload).issuperset(required)
            or not set(payload).issubset(required | {"created_at"})
            or not _uuid(payload["manifest_id"])
            or not KEY.fullmatch(payload["target_device_id"])
            or not _uuid(payload["target_device_epoch"])
            or payload["resource_type"] not in {
                "Patient", "DocumentReference", "Coverage", "MedicationStatement"
            }
            or not isinstance(payload["resource_id"], str)
            or not payload["resource_id"]
            or len(payload["resource_id"]) > 128
            or payload["patient_id"] is not None
            and (
                not isinstance(payload["patient_id"], str)
                or not payload["patient_id"]
                or len(payload["patient_id"]) > 128
            )
            or not isinstance(payload["resource"], dict)
            or payload.get("created_at") is not None and (
                not isinstance(payload["created_at"], str)
                or len(payload["created_at"]) > 64
            )
            or payload["resource"].get("resourceType") != payload["resource_type"]
            or payload["resource"].get("id") != payload["resource_id"]
        ):
            raise ValueError("invalid imported resource payload")
    return json.dumps(
        event, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("ascii")


def public_id(private_key: Ed25519PrivateKey) -> str:
    return private_key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    ).hex()


def sign(event: dict[str, Any], private_key: Ed25519PrivateKey) -> dict[str, Any]:
    if event.get("device_id") != public_id(private_key):
        raise ValueError("device key mismatch")
    encoded = canonical(event)
    return {"event": json.loads(encoded), "signature": private_key.sign(DOMAIN + encoded).hex()}


def verify(envelope: Any) -> dict[str, Any]:
    if not isinstance(envelope, dict) or set(envelope) != {"event", "signature"}:
        raise ValueError("invalid management envelope")
    signature = envelope["signature"]
    if not isinstance(signature, str) or not SIGNATURE.fullmatch(signature):
        raise ValueError("invalid management signature")
    encoded = canonical(envelope["event"])
    try:
        Ed25519PublicKey.from_public_bytes(
            bytes.fromhex(envelope["event"]["device_id"])
        ).verify(bytes.fromhex(signature), DOMAIN + encoded)
    except InvalidSignature as exc:
        raise ValueError("invalid management signature") from exc
    return envelope["event"]


def event_hash(envelope: dict[str, Any]) -> str:
    digest = hashes.Hash(hashes.SHA256())
    digest.update(json.dumps(envelope, sort_keys=True, separators=(",", ":")).encode("ascii"))
    return digest.finalize().hex()
