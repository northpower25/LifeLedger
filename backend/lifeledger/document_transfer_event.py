"""Authenticated metadata and encrypted document payload for Marmot messages."""

from __future__ import annotations

import base64
import binascii
import json
import re
import uuid
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

DOMAIN = b"LifeLedger synthetic document transfer v1\x00"
KIND = "lifeledger.document.v1"
KEY = re.compile(r"^[0-9a-f]{64}$")
SIGNATURE = re.compile(r"^[0-9a-f]{128}$")
DIGEST = re.compile(r"^[0-9a-f]{64}$")
FIELDS = {
    "version", "kind", "event_id", "device_id", "device_epoch", "document_id",
    "patient_id", "resource", "object_id", "size", "sha256", "transfer_key",
    "ciphertext", "synthetic",
}
OPTIONAL_FIELDS = {"created_at"}


def _uuid(value: Any) -> bool:
    try:
        parsed = uuid.UUID(value)
    except (ValueError, TypeError, AttributeError):
        return False
    return parsed.version == 4 and str(parsed) == value


def canonical_event(event: Any) -> bytes:
    if (
        not isinstance(event, dict)
        or not set(event).issuperset(FIELDS)
        or not set(event).issubset(FIELDS | OPTIONAL_FIELDS)
    ):
        raise ValueError("invalid document event")
    if event["version"] != 1 or event["kind"] != KIND or event["synthetic"] is not True:
        raise ValueError("unsupported document event")
    if not all(_uuid(event[name]) for name in (
        "event_id", "device_epoch", "document_id", "patient_id", "object_id"
    )):
        raise ValueError("invalid document identifier")
    if not isinstance(event["device_id"], str) or not KEY.fullmatch(event["device_id"]):
        raise ValueError("invalid device id")
    if (
        type(event["size"]) is not int or not 0 < event["size"] <= 100 * 1024 * 1024
        or not isinstance(event["sha256"], str) or not DIGEST.fullmatch(event["sha256"])
    ):
        raise ValueError("invalid document metadata")
    resource = event["resource"]
    if (
        not isinstance(resource, dict) or resource.get("resourceType") != "DocumentReference"
        or resource.get("id") != event["document_id"]
        or resource.get("subject") != {"reference": f"Patient/{event['patient_id']}"}
        or not isinstance(resource.get("content"), list)
        or resource.get("extension") != [
            {"url": "urn:lifeledger:synthetic-data", "valueBoolean": True}
        ]
    ):
        raise ValueError("invalid document reference")
    attachment = resource["content"][0].get("attachment") if len(resource["content"]) == 1 else None
    if (
        not isinstance(attachment, dict) or "data" in attachment or "url" in attachment
        or attachment.get("size") != event["size"] or attachment.get("hash") is None
        or resource.get("status") != "current"
        or attachment.get("contentType") not in ("text/plain", "application/pdf", "image/png")
    ):
        raise ValueError("invalid document attachment")
    created_at = event.get("created_at")
    if created_at is not None and (
        not isinstance(created_at, str) or len(created_at) > 64
    ):
        raise ValueError("invalid document timestamp")
    try:
        if base64.b64decode(attachment["hash"], validate=True) != bytes.fromhex(event["sha256"]):
            raise ValueError("document hash mismatch")
    except (ValueError, TypeError, binascii.Error) as exc:
        raise ValueError("invalid document hash") from exc
    try:
        key = base64.b64decode(event["transfer_key"], validate=True)
        ciphertext = base64.b64decode(event["ciphertext"], validate=True)
    except (ValueError, TypeError, binascii.Error) as exc:
        raise ValueError("invalid document encoding") from exc
    if len(key) != 32 or len(ciphertext) != event["size"] + 61:
        raise ValueError("invalid encrypted document")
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
    canonical = canonical_event(event)
    return {"event": json.loads(canonical), "signature": private_key.sign(DOMAIN + canonical).hex()}


def verify(envelope: Any) -> dict[str, Any]:
    if not isinstance(envelope, dict) or set(envelope) != {"event", "signature"}:
        raise ValueError("invalid document envelope")
    signature = envelope["signature"]
    if not isinstance(signature, str) or not SIGNATURE.fullmatch(signature):
        raise ValueError("invalid signature")
    canonical = canonical_event(envelope["event"])
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(envelope["event"]["device_id"])).verify(
            bytes.fromhex(signature), DOMAIN + canonical
        )
    except InvalidSignature as exc:
        raise ValueError("invalid document signature") from exc
    return envelope["event"]
