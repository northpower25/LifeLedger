"""Standalone Windows-protected TOTP state; not an authentication endpoint."""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import uuid
from pathlib import Path
from typing import Literal

from fido2.webauthn import AttestedCredentialData
from cryptography.exceptions import InvalidTag

from .crypto import b64decode, b64encode, decrypt_json, derive_backup_object_key, encrypt_json
from .database_lock import DatabaseStateLock
from .passkey_verification import PasskeyCeremonies, PasskeyCredential
from .totp import totp_step
from .windows_key_wrapper import _transform, open_windows_key

_CONTEXT = b"LifeLedger identity store v1\0"
_MAX_STORE_BYTES = 16_384
_TOTP_SECRET = re.compile(r"[A-Z2-7]{32}\Z")
_TOTP_CODE = re.compile(r"[0-9]{6}\Z")
_BACKUP_CONTEXT = b"LifeLedger portable identity backup v1\0"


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
        self._validate_record(record)
        return record

    def _validate_record(self, record: object) -> None:
        if (
            not isinstance(record, dict)
            or set(record) not in (
                {"version", "owner_id", "totp_secret", "last_totp_step"},
                {"version", "owner_id", "totp_secret", "last_totp_step", "windows"},
                {"version", "owner_id", "totp_secret", "last_totp_step", "passkey", "mfa_policy"},
                {"version", "owner_id", "totp_secret", "last_totp_step", "windows", "passkey", "mfa_policy"},
            )
            or type(record["version"]) is not int
            or record["version"] != (2 if "passkey" in record else 1)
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
        if record["version"] == 2:
            passkey = record["passkey"]
            if (
                record["mfa_policy"] not in ("passkey", "passkey_totp_any", "passkey_totp")
                or not isinstance(passkey, dict)
                or set(passkey) != {"credential_data", "sign_count", "backup_eligible"}
                or type(passkey["sign_count"]) is not int
                or not 0 <= passkey["sign_count"] <= 0xFFFFFFFF
                or type(passkey["backup_eligible"]) is not bool
            ):
                raise IdentityStoreError("Invalid passkey state.")
            try:
                data = b64decode(passkey["credential_data"])
                if not 1 <= len(data) <= 4096:
                    raise ValueError("Invalid credential size.")
                credential = AttestedCredentialData(data)
                if not 1 <= len(credential.credential_id) <= 1024:
                    raise ValueError("Invalid credential ID.")
            except (TypeError, ValueError, KeyError) as exc:
                raise IdentityStoreError("Invalid passkey state.") from exc

    def export_backup_state(self, *, include_windows: bool = False) -> dict:
        """Return authenticated identity metadata for an encrypted backup."""
        with self._lock:
            record = self._read()
            if not include_windows:
                record.pop("windows", None)
            return record

    def seal_backup_state(self, data_key: bytes) -> bytes:
        """Encrypt identity state including the user-bound Windows wrapper.

        The Windows wrapper remains DPAPI-bound to the original Windows account.
        Copying a backup to another account restores no usable Hello binding.
        """
        return encrypt_json(
            derive_backup_object_key(data_key),
            self.export_backup_state(include_windows=True),
            _BACKUP_CONTEXT + uuid.UUID(self.owner_id).bytes,
        )

    def open_backup_state(self, data_key: bytes, ciphertext: bytes) -> dict:
        """Authenticate and validate a snapshot before restoring identity state."""
        if not isinstance(ciphertext, bytes) or not 1 <= len(ciphertext) <= _MAX_STORE_BYTES:
            raise IdentityStoreError("Invalid identity backup size.")
        record = decrypt_json(
            derive_backup_object_key(data_key), ciphertext,
            _BACKUP_CONTEXT + uuid.UUID(self.owner_id).bytes,
        )
        if not isinstance(record, dict):
            raise IdentityStoreError("Invalid identity backup state.")
        self._validate_record(record)
        return record

    def restore_backup_state(
        self, record: dict, *, merge_existing: bool = False, retain_windows: bool = False,
        allow_windows: bool = False,
    ) -> None:
        """Protect verified backup metadata for the current Windows user.

        Existing counters must never go backwards when restoring the same
        credential. A device-specific Windows binding is not restored from the
        backup; it may be retained only when explicitly merging an existing
        identity belonging to the same owner and only after the caller has
        verified that the restored data key is identical to the current one.
        """
        if retain_windows and not merge_existing:
            raise ValueError("A Windows binding can only be retained when merging.")
        if (
            not isinstance(record, dict)
            or ("windows" in record and not allow_windows)
        ):
            raise IdentityStoreError("Invalid portable identity state.")
        portable = json.loads(json.dumps(record))
        self._validate_record(portable)
        with self._lock:
            if self.path.exists():
                if not merge_existing:
                    raise FileExistsError("Identity state already exists.")
                current = self._read()
                if (
                    current["totp_secret"] != portable["totp_secret"]
                    or current["version"] != portable["version"]
                    or current.get("mfa_policy") != portable.get("mfa_policy")
                ):
                    raise IdentityStoreError("Backup identity does not match the current identity.")
                if portable["version"] == 2:
                    saved_passkey = portable["passkey"]
                    current_passkey = current["passkey"]
                    if (
                        saved_passkey["credential_data"] != current_passkey["credential_data"]
                        or saved_passkey["backup_eligible"] != current_passkey["backup_eligible"]
                    ):
                        raise IdentityStoreError("Backup passkey does not match the current identity.")
                    saved_passkey["sign_count"] = max(
                        saved_passkey["sign_count"], current_passkey["sign_count"]
                    )
                if "windows" in portable and "windows" in current:
                    if portable["windows"] != current["windows"]:
                        raise IdentityStoreError(
                            "Backup Windows binding does not match the current identity."
                        )
                steps = (current["last_totp_step"], portable["last_totp_step"])
                portable["last_totp_step"] = max(
                    (step for step in steps if step is not None), default=None
                )
                if retain_windows and "windows" in current:
                    portable["windows"] = current["windows"]
            self._write(portable)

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
            if record["version"] != 1:
                raise IdentityStoreError("Passkey verification is required.")
            step = totp_step(record["totp_secret"], code, record["last_totp_step"], now=now)
            if step is None:
                return False
            record["last_totp_step"] = step
            self._write(record)
            return True

    def install_passkey(self, credential: PasskeyCredential, policy: str) -> None:
        if policy not in ("passkey", "passkey_totp_any", "passkey_totp"):
            raise ValueError("Invalid MFA policy.")
        if (
            not isinstance(credential, PasskeyCredential)
            or not isinstance(credential.data, bytes)
            or not 1 <= len(credential.data) <= 4096
            or type(credential.sign_count) is not int
            or not 0 <= credential.sign_count <= 0xFFFFFFFF
            or type(credential.backup_eligible) is not bool
        ):
            raise ValueError("Invalid passkey credential.")
        parsed = AttestedCredentialData(credential.data)
        if not 1 <= len(parsed.credential_id) <= 1024:
            raise ValueError("Invalid credential ID.")
        with self._lock:
            record = self._read()
            if record["version"] != 1:
                raise FileExistsError("Passkey already registered.")
            record["version"] = 2
            record["mfa_policy"] = policy
            record["passkey"] = {
                "credential_data": b64encode(credential.data),
                "sign_count": credential.sign_count,
                "backup_eligible": credential.backup_eligible,
            }
            self._write(record)

    def passkey_info(self) -> tuple[str, bytes]:
        with self._lock:
            record = self._read()
            if record["version"] != 2:
                raise IdentityStoreError("Passkey is not registered.")
            credential = AttestedCredentialData(b64decode(record["passkey"]["credential_data"]))
            return record["mfa_policy"], credential.credential_id

    def verify_passkey_factors(
        self, response: dict, *, challenge: bytes, ceremonies: PasskeyCeremonies,
        purpose: Literal["login", "reauthenticate"],
        code: str | None = None, now: float | None = None,
    ) -> bool:
        """Consume the challenge and atomically persist both replay counters."""
        with self._lock:
            record = self._read()
            if record["version"] != 2:
                raise IdentityStoreError("Passkey is not registered.")
            saved = record["passkey"]
            credential = PasskeyCredential(
                b64decode(saved["credential_data"]), saved["sign_count"], saved["backup_eligible"]
            )
            credential_id = AttestedCredentialData(credential.data).credential_id
            counter = ceremonies.authenticate(
                response, challenge=challenge, owner_id=self.owner_id, purpose=purpose,
                binding=credential_id, credential=credential,
            )
            if record["mfa_policy"] == "passkey_totp":
                if not isinstance(code, str) or not _TOTP_CODE.fullmatch(code):
                    return False
                step = totp_step(record["totp_secret"], code, record["last_totp_step"], now=now)
                if step is None:
                    return False
                record["last_totp_step"] = step
            saved["sign_count"] = counter
            self._write(record)
            return True

    def verify_totp_for_any_policy(self, code: str, *, now: float | None = None) -> bool:
        with self._lock:
            record = self._read()
            if record["version"] != 2 or record["mfa_policy"] != "passkey_totp_any":
                raise IdentityStoreError("TOTP alternative is not enabled.")
            if not isinstance(code, str) or not _TOTP_CODE.fullmatch(code):
                return False
            step = totp_step(
                record["totp_secret"], code, record["last_totp_step"], now=now
            )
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
            binding = {
                "credential_id": windows["credential_id"],
                "public_key": b64decode(windows["public_key"]),
                "algorithm": windows["algorithm"],
                "protected_key": b64decode(windows["protected_key"]),
                "wrapped_dek": b64decode(windows["wrapped_dek"]),
            }
            open_windows_key(
                binding["protected_key"],
                self.owner_id,
                binding["credential_id"],
            )
            return binding

    def has_windows_binding(self) -> bool:
        try:
            self.windows_binding()
            return True
        except (IdentityStoreError, InvalidTag, OSError, RuntimeError, ValueError):
            return False

    def remove_windows_binding(self) -> None:
        with self._lock:
            record = self._read()
            record.pop("windows", None)
            self._write(record)

    def totp_seed(self) -> str:
        with self._lock:
            return self._read()["totp_secret"]
