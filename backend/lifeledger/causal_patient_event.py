"""Signed synthetic patient event format, not a device enrollment protocol."""

from __future__ import annotations

import json
import re
import uuid
from datetime import date
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

DOMAIN = b"LifeLedger synthetic patient event v1\x00"
STREAM = "synthetic.patient.v1"
MAX_EVENT_BYTES = 60_000
MAX_PARENTS = 32
FIELDS = frozenset({"current_name", "previous_names", "birth_date", "gender", "telecom", "addresses"})
EVENT_KEYS = frozenset({
    "version", "stream", "event_id", "resource_id", "device_id", "device_epoch",
    "device_sequence", "parents", "operation", "changes", "synthetic",
})
OPTIONAL_EVENT_KEYS = frozenset({"created_at"})
HEX_KEY = re.compile(r"^[0-9a-f]{64}$")
HEX_SIGNATURE = re.compile(r"^[0-9a-f]{128}$")


def _uuid4(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        parsed = uuid.UUID(value)
    except ValueError:
        return False
    return parsed.version == 4 and str(parsed) == value


def _text(value: Any, *, limit: int = 1024) -> bool:
    return isinstance(value, str) and 0 < len(value) <= limit and bool(value.strip())


def _validate_changes(changes: Any) -> None:
    if not isinstance(changes, dict) or not changes or not set(changes) <= FIELDS:
        raise ValueError("invalid patient changes")
    if "current_name" in changes and not _text(changes["current_name"]):
        raise ValueError("invalid patient name")
    if "previous_names" in changes and (
        not isinstance(changes["previous_names"], list)
        or not all(_text(name) for name in changes["previous_names"])
    ):
        raise ValueError("invalid previous names")
    if "birth_date" in changes:
        value = changes["birth_date"]
        if not isinstance(value, str):
            raise ValueError("invalid birth date")
        try:
            parsed = date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError("invalid birth date") from exc
        if parsed.isoformat() != value:
            raise ValueError("invalid birth date")
    if "gender" in changes and changes["gender"] not in ("male", "female", "other", "unknown"):
        raise ValueError("invalid gender")
    if "telecom" in changes:
        telecom = changes["telecom"]
        if not isinstance(telecom, list):
            raise ValueError("invalid telecom")
        for item in telecom:
            if (
                not isinstance(item, dict)
                or not {"system", "value"} <= set(item) <= {"system", "value", "use"}
                or item["system"] not in ("phone", "email")
                or not _text(item["value"])
                or ("use" in item and item["use"] not in ("home", "work", "mobile"))
            ):
                raise ValueError("invalid telecom")
    if "addresses" in changes:
        addresses = changes["addresses"]
        if not isinstance(addresses, list):
            raise ValueError("invalid addresses")
        for item in addresses:
            if not isinstance(item, dict) or not set(item) <= {"line", "city", "postalCode", "country"}:
                raise ValueError("invalid address")
            for key, value in item.items():
                if key == "line":
                    if not isinstance(value, list) or not all(isinstance(line, str) for line in value):
                        raise ValueError("invalid address")
                elif not isinstance(value, str):
                    raise ValueError("invalid address")


def canonical_event(event: Any) -> bytes:
    """Validate and serialize v1 using sorted keys and ASCII JSON, without signature."""
    if (
        not isinstance(event, dict)
        or not set(event).issuperset(EVENT_KEYS)
        or not set(event).issubset(EVENT_KEYS | OPTIONAL_EVENT_KEYS)
    ):
        raise ValueError("invalid event fields")
    if type(event["version"]) is not int or event["version"] != 1 or event["stream"] != STREAM:
        raise ValueError("unsupported event format")
    if "created_at" in event and (
        not isinstance(event["created_at"], str)
        or len(event["created_at"]) > 64
    ):
        raise ValueError("invalid created_at")
    if event["synthetic"] is not True:
        raise ValueError("synthetic event required")
    if not all(_uuid4(event[key]) for key in ("event_id", "resource_id", "device_epoch")):
        raise ValueError("invalid event identifier")
    device_id = event["device_id"]
    if not isinstance(device_id, str) or not HEX_KEY.fullmatch(device_id):
        raise ValueError("invalid device id")
    sequence = event["device_sequence"]
    if type(sequence) is not int or not 1 <= sequence <= 2**63 - 1:
        raise ValueError("invalid device sequence")
    parents = event["parents"]
    if (
        not isinstance(parents, list)
        or len(parents) > MAX_PARENTS
        or not all(_uuid4(parent) for parent in parents)
        or parents != sorted(set(parents))
        or event["event_id"] in parents
    ):
        raise ValueError("invalid parents")
    operation = event["operation"]
    if operation == "create":
        _validate_changes(event["changes"])
        if parents or set(event["changes"]) != FIELDS:
            raise ValueError("invalid create")
    elif operation == "update":
        if not parents:
            raise ValueError("missing parents")
        _validate_changes(event["changes"])
    elif operation == "tombstone":
        if not parents or event["changes"] != {}:
            raise ValueError("invalid tombstone")
    else:
        raise ValueError("invalid operation")
    try:
        json.dumps(event, ensure_ascii=False, allow_nan=False).encode("utf-8")
        canonical = json.dumps(
            event, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode("ascii")
    except (TypeError, ValueError, RecursionError) as exc:
        raise ValueError("invalid event encoding") from exc
    if len(canonical) > MAX_EVENT_BYTES:
        raise ValueError("event too large")
    return canonical


def public_device_id(private_key: Ed25519PrivateKey) -> str:
    return private_key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    ).hex()


def sign_event(event: dict[str, Any], private_key: Ed25519PrivateKey) -> dict[str, Any]:
    if event.get("device_id") != public_device_id(private_key):
        raise ValueError("device key mismatch")
    canonical = canonical_event(event)
    return {"event": json.loads(canonical), "signature": private_key.sign(DOMAIN + canonical).hex()}


def verify_event(envelope: Any) -> bytes:
    """Verify event signature and return the immutable canonical event bytes.

    Verification alone does not establish device enrollment, consent, capability,
    parent validity, or permission to apply or republish the event.
    """
    if not isinstance(envelope, dict) or set(envelope) != {"event", "signature"}:
        raise ValueError("invalid envelope")
    signature = envelope["signature"]
    if not isinstance(signature, str) or not HEX_SIGNATURE.fullmatch(signature):
        raise ValueError("invalid signature encoding")
    canonical = canonical_event(envelope["event"])
    public_key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(envelope["event"]["device_id"]))
    try:
        public_key.verify(bytes.fromhex(signature), DOMAIN + canonical)
    except InvalidSignature as exc:
        raise ValueError("invalid signature") from exc
    return canonical
