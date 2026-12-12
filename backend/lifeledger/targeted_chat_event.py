"""Signed recipient envelopes for synthetic own-device test messages."""

from __future__ import annotations

import json
import re
import uuid
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

KIND = "lifeledger.test-chat.v2"
DOMAIN = b"LifeLedger targeted chat v2\x00"
KEY = re.compile(r"^[0-9a-f]{64}$")
SIGNATURE = re.compile(r"^[0-9a-f]{128}$")
FIELDS = {
    "v", "kind", "event_id", "origin", "device_epoch", "created_at", "text",
    "recipient_device_ids", "synthetic",
}


def canonical(event: Any) -> bytes:
    if not isinstance(event, dict) or set(event) != FIELDS:
        raise ValueError("invalid chat event")
    if event["v"] != 2 or event["kind"] != KIND or event["synthetic"] is not True:
        raise ValueError("unsupported chat event")
    recipients = event["recipient_device_ids"]
    try:
        uuid.UUID(event["event_id"])
        uuid.UUID(event["device_epoch"])
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError("invalid chat identifier") from exc
    if (
        not isinstance(event["origin"], str) or not KEY.fullmatch(event["origin"])
        or not isinstance(recipients, list) or not recipients
        or len(recipients) > 256 or len(set(recipients)) != len(recipients)
        or not all(isinstance(item, str) and KEY.fullmatch(item) for item in recipients)
        or not isinstance(event["text"], str) or not event["text"].strip()
        or len(event["text"].encode("utf-8")) > 4096
        or not isinstance(event["created_at"], str) or len(event["created_at"]) > 64
    ):
        raise ValueError("invalid chat event fields")
    return json.dumps(
        event, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("ascii")


def sign(event: dict[str, Any], private_key: Ed25519PrivateKey) -> dict[str, Any]:
    public = private_key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    ).hex()
    if event.get("origin") != public:
        raise ValueError("device key mismatch")
    encoded = canonical(event)
    return {"event": json.loads(encoded), "signature": private_key.sign(DOMAIN + encoded).hex()}


def verify(envelope: Any) -> dict[str, Any]:
    if not isinstance(envelope, dict) or set(envelope) != {"event", "signature"}:
        raise ValueError("invalid chat envelope")
    signature = envelope["signature"]
    if not isinstance(signature, str) or not SIGNATURE.fullmatch(signature):
        raise ValueError("invalid chat signature")
    encoded = canonical(envelope["event"])
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(envelope["event"]["origin"])).verify(
            bytes.fromhex(signature), DOMAIN + encoded
        )
    except InvalidSignature as exc:
        raise ValueError("invalid chat signature") from exc
    return envelope["event"]
