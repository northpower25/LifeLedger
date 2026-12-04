"""Standalone Windows-protected TOTP state; not an authentication endpoint."""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import uuid
from pathlib import Path

from .database_lock import DatabaseStateLock
from .totp import totp_step
from .windows_key_wrapper import _transform

_CONTEXT = b"LifeLedger identity store v1\0"
_MAX_STORE_BYTES = 16_384
_TOTP_SECRET = re.compile(r"[A-Z2-7]{32}\Z")
_TOTP_CODE = re.compile(r"[0-9]{6}\Z")


class IdentityStoreError(RuntimeError):
    """The protected identity state is missing, invalid, or unsupported."""


class IdentityStore:
    """Protect TOTP state independently of the health-data DEK."""

    def __init__(self, path: Path, owner_id: str):
        self.path = Path(path)
        try:
            owner = uuid.UUID(owner_id)
        except (ValueError, TypeError, AttributeError) as exc:
            raise ValueError("Owner ID must be a UUID.") from exc
        self.owner_id = str(owner)
        self._entropy = hashlib.sha256(_CONTEXT + owner.bytes).digest()
        self._lock = DatabaseStateLock(self.path)

    def _write(self, record: dict) -> None:
        plaintext = json.dumps(record, sort_keys=True, separators=(",", ":")).encode()
        protected = _transform(plaintext, self._entropy, protect=True)
        if not 0 < len(protected) <= _MAX_STORE_BYTES:
            raise IdentityStoreError("Invalid protected identity state size.")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, name = tempfile.mkstemp(
            prefix=self.path.name + ".", suffix=".tmp", dir=self.path.parent
        )
        try:
            with os.fdopen(descriptor, "wb") as target:
                if os.name != "nt":
                    os.fchmod(target.fileno(), 0o600)
                target.write(protected)
                target.flush()
                os.fsync(target.fileno())
            os.replace(name, self.path)
            if os.name != "nt":
                directory = os.open(self.path.parent, os.O_RDONLY)
                try:
                    os.fsync(directory)
                finally:
                    os.close(directory)
        finally:
            Path(name).unlink(missing_ok=True)

    def _read(self) -> dict:
        with self.path.open("rb") as source:
            protected = source.read(_MAX_STORE_BYTES + 1)
        if not 0 < len(protected) <= _MAX_STORE_BYTES:
            raise IdentityStoreError("Invalid protected identity state size.")
        plaintext = _transform(protected, self._entropy, protect=False)
        try:
            record = json.loads(plaintext)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise IdentityStoreError("Invalid identity state.") from exc
        if (
            not isinstance(record, dict)
            or set(record) != {"version", "owner_id", "totp_secret", "last_totp_step"}
            or type(record["version"]) is not int
            or record["version"] != 1
            or record["owner_id"] != self.owner_id
            or not isinstance(record["totp_secret"], str)
            or not _TOTP_SECRET.fullmatch(record["totp_secret"])
            or (record["last_totp_step"] is not None and
                (type(record["last_totp_step"]) is not int or record["last_totp_step"] < 0))
        ):
            raise IdentityStoreError("Invalid or unsupported identity state.")
        return record

    def create(self, totp_secret: str, *, last_totp_step: int | None = None) -> None:
        if not isinstance(totp_secret, str) or not _TOTP_SECRET.fullmatch(totp_secret):
            raise ValueError("Invalid TOTP secret.")
        if last_totp_step is not None and (
            type(last_totp_step) is not int or last_totp_step < 0
        ):
            raise ValueError("Invalid TOTP replay state.")
        with self._lock:
            if self.path.exists():
                raise FileExistsError("Identity state already exists.")
            self._write({
                "version": 1,
                "owner_id": self.owner_id,
                "totp_secret": totp_secret,
                "last_totp_step": last_totp_step,
            })

    def verify_and_consume(self, code: str, *, now: float | None = None) -> bool:
        if not isinstance(code, str) or not _TOTP_CODE.fullmatch(code):
            return False
        with self._lock:
            record = self._read()
            step = totp_step(record["totp_secret"], code, record["last_totp_step"], now=now)
            if step is None:
                return False
            record["last_totp_step"] = step
            self._write(record)
            return True
