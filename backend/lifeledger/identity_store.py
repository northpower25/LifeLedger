"""Standalone Windows-protected TOTP state; not an authentication endpoint."""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import uuid
from pathlib import Path

from .crypto import b64decode, b64encode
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
            or set(record) not in (
                {"version", "owner_id", "totp_secret", "last_totp_step"},
                {"version", "owner_id", "totp_secret", "last_totp_step", "windows"},
            )
            or type(record["version"]) is not int
            or record["version"] != 1
            or record["owner_id"] != self.owner_id
            or not isinstance(record["totp_secret"], str)
            or not _TOTP_SECRET.fullmatch(record["totp_secret"])
            or (record["last_totp_step"] is not None and
                (type(record["last_totp_step"]) is not int or record["last_totp_step"] < 0))
        ):
            raise IdentityStoreError("Invalid or unsupported identity state.")
        if "windows" in record:
            windows = record["windows"]
            if not isinstance(windows, dict) or set(windows) != {
                "credential_id", "public_key", "algorithm", "protected_key", "wrapped_dek"
            }:
                raise IdentityStoreError("Invalid Windows credential state.")
            try:
                uuid.UUID(windows["credential_id"])
                public_key = b64decode(windows["public_key"])
                protected_key = b64decode(windows["protected_key"])
                wrapped_dek = b64decode(windows["wrapped_dek"])
            except (TypeError, ValueError, AttributeError) as exc:
                raise IdentityStoreError("Invalid Windows credential state.") from exc
            if (
                windows["algorithm"] not in ("rsa-pkcs1-sha256", "rsa-pss-sha256")
                or not 1 <= len(public_key) <= 1024
                or not 1 <= len(protected_key) <= 4096
                or len(wrapped_dek) != 60
            ):
                raise IdentityStoreError("Invalid Windows credential state.")
        return record

    def create(
        self, totp_secret: str, *, last_totp_step: int | None = None,
        windows: dict | None = None,
    ) -> None:
        if not isinstance(totp_secret, str) or not _TOTP_SECRET.fullmatch(totp_secret):
            raise ValueError("Invalid TOTP secret.")
        if last_totp_step is not None and (
            type(last_totp_step) is not int or last_totp_step < 0
        ):
            raise ValueError("Invalid TOTP replay state.")
        with self._lock:
            if self.path.exists():
                raise FileExistsError("Identity state already exists.")
            record = {
                "version": 1,
                "owner_id": self.owner_id,
                "totp_secret": totp_secret,
                "last_totp_step": last_totp_step,
            }
            if windows is not None:
                record["windows"] = self._encode_windows_binding(**windows)
            self._write(record)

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

    @staticmethod
    def _encode_windows_binding(
        credential_id: str, public_key: bytes, algorithm: str,
        protected_key: bytes, wrapped_dek: bytes,
    ) -> dict:
        try:
            credential = str(uuid.UUID(credential_id))
        except (ValueError, TypeError, AttributeError) as exc:
            raise ValueError("Invalid Windows credential ID.") from exc
        if (
            algorithm not in ("rsa-pkcs1-sha256", "rsa-pss-sha256")
            or not isinstance(public_key, bytes) or not 1 <= len(public_key) <= 1024
            or not isinstance(protected_key, bytes) or not 1 <= len(protected_key) <= 4096
            or not isinstance(wrapped_dek, bytes) or len(wrapped_dek) != 60
        ):
            raise ValueError("Invalid Windows credential state.")
        return {
            "credential_id": credential,
            "public_key": b64encode(public_key),
            "algorithm": algorithm,
            "protected_key": b64encode(protected_key),
            "wrapped_dek": b64encode(wrapped_dek),
        }

    def install_windows_binding(
        self, credential_id: str, public_key: bytes, algorithm: str,
        protected_key: bytes, wrapped_dek: bytes,
    ) -> None:
        windows = self._encode_windows_binding(
            credential_id, public_key, algorithm, protected_key, wrapped_dek
        )
        with self._lock:
            record = self._read()
            if "windows" in record:
                raise FileExistsError("Windows credential already registered.")
            record["windows"] = windows
            self._write(record)

    def windows_binding(self) -> dict:
        with self._lock:
            record = self._read()
            if "windows" not in record:
                raise IdentityStoreError("Windows credential is not registered.")
            windows = record["windows"]
            return {
                "credential_id": windows["credential_id"],
                "public_key": b64decode(windows["public_key"]),
                "algorithm": windows["algorithm"],
                "protected_key": b64decode(windows["protected_key"]),
                "wrapped_dek": b64decode(windows["wrapped_dek"]),
            }

    def has_windows_binding(self) -> bool:
        with self._lock:
            return "windows" in self._read()

    def totp_seed(self) -> str:
        with self._lock:
            return self._read()["totp_secret"]
