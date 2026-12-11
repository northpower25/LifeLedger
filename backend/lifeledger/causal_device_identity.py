"""Local Windows-protected signing identity; enrollment is a separate step."""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import uuid
from dataclasses import dataclass
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from .causal_patient_event import public_device_id
from .database_lock import DatabaseStateLock
from .windows_key_wrapper import _transform

_CONTEXT = b"LifeLedger causal device identity v1\x00"
_MAX_PROTECTED_BYTES = 16_384


class CausalDeviceIdentityError(RuntimeError):
    """The protected local signing identity is invalid."""


@dataclass(frozen=True)
class CausalDeviceIdentity:
    private_key: Ed25519PrivateKey
    device_id: str
    device_epoch: str


class CausalDeviceIdentityStore:
    """Explicitly create/load a device identity outside the portable database.

    Creation is never a substitute for enrollment. Backup restore and clone
    detection must be resolved separately before the identity may sign events.
    """

    def __init__(self, path: Path, owner_id: str):
        try:
            owner = uuid.UUID(owner_id)
        except (ValueError, TypeError, AttributeError) as exc:
            raise ValueError("owner must be a UUID") from exc
        if str(owner) != owner_id:
            raise ValueError("owner must be a canonical UUID")
        self.path = Path(path)
        self.owner_id = owner_id
        self._entropy = hashlib.sha256(_CONTEXT + owner.bytes).digest()
        self._lock = DatabaseStateLock(self.path)

    def create(self) -> CausalDeviceIdentity:
        """Create once; never overwrite a damaged or existing identity."""
        with self._lock:
            private_key = Ed25519PrivateKey.generate()
            device_id = public_device_id(private_key)
            device_epoch = str(uuid.uuid4())
            private_bytes = private_key.private_bytes(
                serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
                serialization.NoEncryption(),
            )
            plaintext = json.dumps({
                "version": 1, "owner_id": self.owner_id, "device_id": device_id,
                "device_epoch": device_epoch,
                "private_key": base64.b64encode(private_bytes).decode("ascii"),
            }, sort_keys=True, separators=(",", ":")).encode("utf-8")
            protected = _transform(plaintext, self._entropy, protect=True)
            if not 0 < len(protected) <= _MAX_PROTECTED_BYTES:
                raise CausalDeviceIdentityError("invalid protected identity length")
            self.path.parent.mkdir(parents=True, exist_ok=True)
            descriptor = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            try:
                with os.fdopen(descriptor, "wb") as target:
                    target.write(protected)
                    target.flush()
                    os.fsync(target.fileno())
            except BaseException:
                self.path.unlink(missing_ok=True)
                raise
            if os.name != "nt":
                directory = os.open(self.path.parent, os.O_RDONLY)
                try:
                    os.fsync(directory)
                finally:
                    os.close(directory)
            return CausalDeviceIdentity(private_key, device_id, device_epoch)

    def load(self) -> CausalDeviceIdentity:
        with self._lock:
            with self.path.open("rb") as source:
                protected = source.read(_MAX_PROTECTED_BYTES + 1)
            if not 0 < len(protected) <= _MAX_PROTECTED_BYTES:
                raise CausalDeviceIdentityError("invalid protected identity length")
            plaintext = _transform(protected, self._entropy, protect=False)
            try:
                record = json.loads(plaintext)
                if (
                    not isinstance(record, dict)
                    or set(record) != {"version", "owner_id", "device_id", "device_epoch", "private_key"}
                    or type(record["version"]) is not int
                    or record["version"] != 1
                    or record["owner_id"] != self.owner_id
                    or not isinstance(record["private_key"], str)
                ):
                    raise ValueError("invalid identity")
                epoch = uuid.UUID(record["device_epoch"])
                if epoch.version != 4 or str(epoch) != record["device_epoch"]:
                    raise ValueError("invalid epoch")
                secret = base64.b64decode(record["private_key"], validate=True)
                private_key = Ed25519PrivateKey.from_private_bytes(secret)
                device_id = public_device_id(private_key)
                if record["device_id"] != device_id:
                    raise ValueError("invalid public key")
            except (ValueError, TypeError, KeyError, UnicodeDecodeError, binascii.Error) as exc:
                raise CausalDeviceIdentityError("invalid local device identity") from exc
            return CausalDeviceIdentity(private_key, device_id, str(epoch))
