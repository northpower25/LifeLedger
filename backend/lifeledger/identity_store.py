"""Standalone Windows-protected TOTP state; not an authentication endpoint."""

from __future__ import annotations

import hashlib
import hmac
import datetime
import json
import os
import re
import tempfile
import uuid
from pathlib import Path
from typing import Any, Literal

from fido2.webauthn import AttestedCredentialData
from cryptography.exceptions import InvalidTag

from .crypto import b64decode, b64encode, decrypt_json, derive_backup_object_key, encrypt_json
from .database_lock import DatabaseStateLock
from .database import IDENTITY_VERSION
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
        return self._normalize_record(record)

    @staticmethod
    def _legacy_id(owner_id: str, kind: str) -> str:
        return str(uuid.uuid5(uuid.UUID(owner_id), f"lifeledger:{kind}"))

    def _normalize_record(self, record: dict) -> dict:
        if record["version"] == 3:
            record.setdefault("identity_version", IDENTITY_VERSION)
            return record
        try:
            created_at = datetime.datetime.fromtimestamp(
                self.path.stat().st_mtime, datetime.timezone.utc
            ).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        except OSError:
            created_at = datetime.datetime.now(datetime.timezone.utc).replace(
                microsecond=0
            ).isoformat().replace("+00:00", "Z")
        normalized = {
            "version": 3,
            "identity_version": IDENTITY_VERSION,
            "owner_id": self.owner_id,
            "mfa_policy": record.get("mfa_policy", "totp"),
            "totps": [{
                "id": self._legacy_id(self.owner_id, "totp"),
                "label": "Primary authenticator",
                "secret": record["totp_secret"],
                "last_totp_step": record["last_totp_step"],
                "created_at": created_at,
            }],
            "passkeys": [],
        }
        if record["version"] == 2:
            credential = AttestedCredentialData(
                b64decode(record["passkey"]["credential_data"])
            )
            normalized["passkeys"] = [{
                "id": self._legacy_id(self.owner_id, "passkey"),
                "label": "Primary passkey",
                "credential_data": record["passkey"]["credential_data"],
                "sign_count": record["passkey"]["sign_count"],
                "backup_eligible": record["passkey"]["backup_eligible"],
                "created_at": created_at,
                "credential_id": b64encode(credential.credential_id),
            }]
        if "windows" in record:
            normalized["windows"] = record["windows"]
        return normalized

    def _validate_record(self, record: object) -> None:
        if isinstance(record, dict) and record.get("version") == 3:
            required = {"version", "owner_id", "mfa_policy", "totps", "passkeys"}
            marked = required | {"identity_version"}
            if set(record) not in (
                required,
                required | {"windows"},
                marked,
                marked | {"windows"},
            ):
                raise IdentityStoreError("Invalid identity state.")
            if (
                record.get("identity_version", IDENTITY_VERSION) != IDENTITY_VERSION
                or
                record["owner_id"] != self.owner_id
                or record["mfa_policy"] not in (
                    "totp", "passkey", "passkey_totp_any", "passkey_totp"
                )
                or not isinstance(record["totps"], list)
                or not isinstance(record["passkeys"], list)
                or len(record["totps"]) > 16
                or len(record["passkeys"]) > 16
            ):
                raise IdentityStoreError("Invalid identity credentials.")
            seen_totps: set[str] = set()
            for item in record["totps"]:
                if (
                    not isinstance(item, dict)
                    or set(item) != {"id", "label", "secret", "last_totp_step", "created_at"}
                ):
                    raise IdentityStoreError("Invalid TOTP credential state.")
                try:
                    credential_id = str(uuid.UUID(item["id"]))
                except (ValueError, TypeError, AttributeError) as exc:
                    raise IdentityStoreError("Invalid TOTP credential ID.") from exc
                if (
                    credential_id in seen_totps
                    or not isinstance(item["label"], str)
                    or not 1 <= len(item["label"].encode()) <= 128
                    or not isinstance(item["secret"], str)
                    or not _TOTP_SECRET.fullmatch(item["secret"])
                    or (
                        item["last_totp_step"] is not None
                        and (
                            type(item["last_totp_step"]) is not int
                            or item["last_totp_step"] < 0
                        )
                    )
                    or not isinstance(item["created_at"], str)
                ):
                    raise IdentityStoreError("Invalid TOTP credential state.")
                seen_totps.add(credential_id)
            seen_passkeys: set[str] = set()
            seen_hardware: set[bytes] = set()
            for item in record["passkeys"]:
                if (
                    not isinstance(item, dict)
                    or set(item) != {
                        "id", "label", "credential_data", "sign_count",
                        "backup_eligible", "created_at", "credential_id",
                    }
                ):
                    raise IdentityStoreError("Invalid passkey credential state.")
                try:
                    credential_uuid = str(uuid.UUID(item["id"]))
                    data = b64decode(item["credential_data"])
                    credential_id = b64decode(item["credential_id"])
                    parsed = AttestedCredentialData(data)
                except (TypeError, ValueError, KeyError) as exc:
                    raise IdentityStoreError("Invalid passkey credential state.") from exc
                if (
                    credential_uuid in seen_passkeys
                    or credential_id in seen_hardware
                    or parsed.credential_id != credential_id
                    or not isinstance(item["label"], str)
                    or not 1 <= len(item["label"].encode()) <= 128
                    or type(item["sign_count"]) is not int
                    or not 0 <= item["sign_count"] <= 0xFFFFFFFF
                    or type(item["backup_eligible"]) is not bool
                    or not isinstance(item["created_at"], str)
                ):
                    raise IdentityStoreError("Invalid passkey credential state.")
                seen_passkeys.add(credential_uuid)
                seen_hardware.add(credential_id)
            if (
                record["mfa_policy"] in ("totp", "passkey_totp")
                and not record["totps"]
            ):
                raise IdentityStoreError("The MFA policy requires a TOTP credential.")
            if (
                record["mfa_policy"] in ("passkey", "passkey_totp")
                and not record["passkeys"]
            ):
                raise IdentityStoreError("Passkey policy requires a passkey.")
            if (
                record["mfa_policy"] == "passkey_totp_any"
                and not record["passkeys"]
                and not record["totps"]
            ):
                raise IdentityStoreError("The MFA policy requires a credential.")
            self._validate_windows(record)
            return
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
        self._validate_windows(record)

    def _validate_windows(self, record: dict) -> None:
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
        return self._normalize_record(record)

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
        portable = self._normalize_record(portable)
        with self._lock:
            if self.path.exists():
                if not merge_existing:
                    raise FileExistsError("Identity state already exists.")
                current = self._read()
                if current.get("mfa_policy") != portable.get("mfa_policy"):
                    raise IdentityStoreError("Backup identity does not match the current identity.")
                current_totps = {item["id"]: item for item in current["totps"]}
                for saved in portable["totps"]:
                    existing = current_totps.get(saved["id"])
                    if existing is None:
                        continue
                    if saved["secret"] != existing["secret"]:
                        raise IdentityStoreError(
                            "Backup TOTP does not match the current identity."
                        )
                    steps = (existing["last_totp_step"], saved["last_totp_step"])
                    saved["last_totp_step"] = max(
                        (step for step in steps if step is not None), default=None
                    )
                current_passkeys = {item["id"]: item for item in current["passkeys"]}
                for saved in portable["passkeys"]:
                    existing = current_passkeys.get(saved["id"])
                    if existing is None:
                        continue
                    if (
                        saved["credential_data"] != existing["credential_data"]
                        or saved["backup_eligible"] != existing["backup_eligible"]
                    ):
                        raise IdentityStoreError(
                            "Backup passkey does not match the current identity."
                        )
                    saved["sign_count"] = max(
                        saved["sign_count"], existing["sign_count"]
                    )
                if "windows" in portable and "windows" in current:
                    if portable["windows"] != current["windows"]:
                        raise IdentityStoreError(
                            "Backup Windows binding does not match the current identity."
                        )
                if retain_windows and "windows" in current:
                    portable["windows"] = current["windows"]
                portable = current
                for saved in record.get("totps", []):
                    existing = current_totps.get(saved["id"])
                    if existing is not None and saved.get("last_totp_step") is not None:
                        existing["last_totp_step"] = max(
                            existing["last_totp_step"] or 0,
                            saved["last_totp_step"],
                        )
                for saved in record.get("passkeys", []):
                    existing = current_passkeys.get(saved["id"])
                    if existing is not None:
                        existing["sign_count"] = max(
                            existing["sign_count"], saved["sign_count"]
                        )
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
        return self.verify_and_consume_totp(code, now=now)

    def verify_and_consume_totp(
        self, code: str, *, credential_id: str | None = None, now: float | None = None
    ) -> bool:
        return self.consume_totp_step(
            code, credential_id=credential_id, now=now
        ) is not None

    def consume_totp_step(
        self, code: str, *, credential_id: str | None = None, now: float | None = None
    ) -> int | None:
        if not isinstance(code, str) or not _TOTP_CODE.fullmatch(code):
            return None
        with self._lock:
            record = self._read()
            if record["mfa_policy"] == "passkey":
                raise IdentityStoreError("TOTP is not enabled for this policy.")
            if record["mfa_policy"] != "totp" and credential_id is None:
                raise IdentityStoreError("Passkey verification is required.")
            item = self._select_totp(record, credential_id)
            step = totp_step(item["secret"], code, item["last_totp_step"], now=now)
            if step is None:
                return None
            item["last_totp_step"] = step
            self._write(record)
            return step

    def install_passkey(
        self, credential: PasskeyCredential, policy: str,
        label: str = "Primary passkey",
    ) -> None:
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
            record["mfa_policy"] = policy
            if any(
                b64decode(item["credential_id"]) == parsed.credential_id
                for item in record["passkeys"]
            ):
                raise FileExistsError("Passkey already registered.")
            if len(record["passkeys"]) >= 16:
                raise ValueError("Too many passkeys.")
            record["passkeys"].append(self._passkey_record(
                credential, label if not record["passkeys"] else label
            ))
            if policy == "passkey":
                record["totps"] = []
            self._write(record)

    @staticmethod
    def _passkey_record(
        credential: PasskeyCredential, label: str, *, item_id: str | None = None
    ) -> dict:
        parsed = AttestedCredentialData(credential.data)
        return {
            "id": item_id or str(uuid.uuid4()),
            "label": label,
            "credential_data": b64encode(credential.data),
            "sign_count": credential.sign_count,
            "backup_eligible": credential.backup_eligible,
            "created_at": datetime.datetime.now(datetime.timezone.utc)
                .replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            "credential_id": b64encode(parsed.credential_id),
        }

    def passkey_info(self) -> tuple[str, bytes]:
        with self._lock:
            record = self._read()
            if not record["passkeys"]:
                raise IdentityStoreError("Passkey is not registered.")
            return record["mfa_policy"], b64decode(record["passkeys"][0]["credential_id"])

    def passkeys(self) -> list[dict[str, str]]:
        with self._lock:
            return [
                {
                    "id": item["id"],
                    "label": item["label"],
                    "credential_id": item["credential_id"],
                    "created_at": item["created_at"],
                }
                for item in sorted(
                    self._read()["passkeys"],
                    key=lambda item: (item["created_at"], item["id"]),
                )
            ]

    def passkey_hardware_id(self, credential_id: str | None = None) -> bytes:
        with self._lock:
            return b64decode(
                self._select_passkey(self._read(), credential_id)["credential_id"]
            )

    def passkey_recovery_record(self, credential_id: str) -> dict[str, Any]:
        with self._lock:
            item = self._select_passkey(self._read(), credential_id)
            return {
                "version": 1,
                "owner_id": self.owner_id,
                "credential_id": item["id"],
                "label": item["label"],
                "credential_data": item["credential_data"],
                "sign_count": item["sign_count"],
                "backup_eligible": item["backup_eligible"],
            }

    def reconnect_passkey(
        self, credential: PasskeyCredential, label: str, sign_count: int,
    ) -> str:
        if not isinstance(label, str) or not 1 <= len(label.encode()) <= 128:
            raise ValueError("Invalid credential label.")
        hardware_id = AttestedCredentialData(credential.data).credential_id
        with self._lock:
            record = self._read()
            for item in record["passkeys"]:
                if b64decode(item["credential_id"]) == hardware_id:
                    item["label"] = label
                    item["sign_count"] = max(item["sign_count"], sign_count)
                    item["backup_eligible"] = credential.backup_eligible
                    self._write(record)
                    return item["id"]
        raise KeyError("Passkey not found.")

    def totps(self) -> list[dict[str, str]]:
        with self._lock:
            return [
                {
                    "id": item["id"],
                    "label": item["label"],
                    "created_at": item["created_at"],
                }
                for item in sorted(
                    self._read()["totps"],
                    key=lambda item: (item["created_at"], item["id"]),
                )
            ]

    def rename_totp(self, credential_id: str, label: str) -> None:
        if not isinstance(label, str) or not 1 <= len(label.encode()) <= 128:
            raise ValueError("Invalid credential label.")
        with self._lock:
            record = self._read()
            self._select_totp(record, credential_id)["label"] = label
            self._write(record)

    def add_passkey(
        self, credential: PasskeyCredential, label: str,
        new_policy: str | None = None,
    ) -> str:
        if not isinstance(label, str) or not 1 <= len(label.encode()) <= 128:
            raise ValueError("Invalid credential label.")
        parsed = AttestedCredentialData(credential.data)
        with self._lock:
            record = self._read()
            if len(record["passkeys"]) >= 16:
                raise ValueError("Too many passkeys.")
            if any(
                b64decode(item["credential_id"]) == parsed.credential_id
                for item in record["passkeys"]
            ):
                raise FileExistsError("Passkey already registered.")
            item = self._passkey_record(credential, label)
            if record["mfa_policy"] == "totp" and new_policy is None:
                raise ValueError("Adding a passkey requires an upgraded MFA policy.")
            record["passkeys"].append(item)
            if new_policy is not None:
                record["mfa_policy"] = self._upgrade_policy(
                    record["mfa_policy"], new_policy
                )
            self._write(record)
            return item["id"]

    @staticmethod
    def _upgrade_policy(current: str, target: str) -> str:
        if target == current:
            return current
        allowed = {
            "totp": {"passkey_totp_any", "passkey_totp"},
            "passkey": {"passkey_totp_any", "passkey_totp"},
            "passkey_totp_any": {"passkey_totp"},
            "passkey_totp": set(),
        }
        if target not in allowed[current]:
            raise ValueError("MFA policy cannot be weakened.")
        return target

    def set_policy(self, target: str) -> None:
        with self._lock:
            record = self._read()
            record["mfa_policy"] = self._upgrade_policy(
                record["mfa_policy"], target
            )
            self._ensure_lockout_safe(record)
            self._write(record)

    def remove_passkey(self, credential_id: str) -> None:
        with self._lock:
            record = self._read()
            remaining = [
                item for item in record["passkeys"] if item["id"] != credential_id
            ]
            if len(remaining) == len(record["passkeys"]):
                raise KeyError("Passkey not found.")
            self._ensure_lockout_safe(record, passkeys=remaining)
            record["passkeys"] = remaining
            self._write(record)

    def add_totp(
        self, secret: str, label: str, *, credential_id: str | None = None,
        last_totp_step: int | None = None, new_policy: str | None = None,
        restore_existing: bool = False,
    ) -> str:
        if (
            not isinstance(secret, str)
            or not _TOTP_SECRET.fullmatch(secret)
            or not isinstance(label, str)
            or not 1 <= len(label.encode()) <= 128
        ):
            raise ValueError("Invalid TOTP credential.")
        with self._lock:
            record = self._read()
            if len(record["totps"]) >= 16:
                raise ValueError("Too many TOTP credentials.")
            existing = next(
                (item for item in record["totps"] if item["secret"] == secret),
                None,
            )
            if existing is not None and restore_existing:
                existing["label"] = label
                self._write(record)
                return existing["id"]
            if existing is not None:
                raise ValueError("TOTP credential already exists.")
            item = {
                "id": str(uuid.UUID(credential_id)) if credential_id else str(uuid.uuid4()),
                "label": label,
                "secret": secret,
                "last_totp_step": last_totp_step,
                "created_at": datetime.datetime.now(datetime.timezone.utc)
                    .replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            }
            if record["mfa_policy"] == "passkey" and new_policy is None:
                raise ValueError("Adding TOTP requires an upgraded MFA policy.")
            record["totps"].append(item)
            if new_policy is not None:
                record["mfa_policy"] = self._upgrade_policy(
                    record["mfa_policy"], new_policy
                )
            self._write(record)
            return item["id"]

    def remove_totp(self, credential_id: str) -> None:
        with self._lock:
            record = self._read()
            remaining = [
                item for item in record["totps"] if item["id"] != credential_id
            ]
            if len(remaining) == len(record["totps"]):
                raise KeyError("TOTP credential not found.")
            self._ensure_lockout_safe(record, totps=remaining)
            record["totps"] = remaining
            self._write(record)

    def can_remove_totp(self, credential_id: str) -> bool:
        with self._lock:
            record = self._read()
            remaining = [
                item for item in record["totps"] if item["id"] != credential_id
            ]
            if len(remaining) == len(record["totps"]):
                return False
            try:
                self._ensure_lockout_safe(record, totps=remaining)
            except ValueError:
                return False
            return True

    def can_remove_passkey(self, credential_id: str) -> bool:
        with self._lock:
            record = self._read()
            remaining = [
                item for item in record["passkeys"] if item["id"] != credential_id
            ]
            if len(remaining) == len(record["passkeys"]):
                return False
            try:
                self._ensure_lockout_safe(record, passkeys=remaining)
            except ValueError:
                return False
            return True

    @staticmethod
    def _ensure_lockout_safe(
        record: dict, *, passkeys: list | None = None, totps: list | None = None
    ) -> None:
        passkeys = record["passkeys"] if passkeys is None else passkeys
        totps = record["totps"] if totps is None else totps
        policy = record["mfa_policy"]
        if policy == "totp" and not totps:
            raise ValueError("The last required TOTP credential cannot be removed.")
        if policy in ("passkey", "passkey_totp_any", "passkey_totp") and not passkeys:
            if policy != "passkey_totp_any" or not totps:
                raise ValueError("The last required passkey cannot be removed.")
        if policy == "passkey_totp" and not totps:
            raise ValueError("The last required TOTP credential cannot be removed.")

    def verify_passkey_factors(
        self, response: dict, *, challenge: bytes, ceremonies: PasskeyCeremonies,
        purpose: Literal["login", "reauthenticate"],
        code: str | None = None, now: float | None = None,
        credential_id: str | None = None,
        totp_credential_id: str | None = None,
    ) -> bool:
        """Consume the challenge and atomically persist both replay counters."""
        with self._lock:
            record = self._read()
            if record["mfa_policy"] not in (
                "passkey", "passkey_totp_any", "passkey_totp"
            ):
                raise IdentityStoreError("Passkeys are not enabled for this policy.")
            if not record["passkeys"]:
                raise IdentityStoreError("Passkey is not registered.")
            saved = self._select_passkey(record, credential_id)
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
                totp = self._select_totp(record, totp_credential_id)
                step = totp_step(totp["secret"], code, totp["last_totp_step"], now=now)
                if step is None:
                    return False
                totp["last_totp_step"] = step
            saved["sign_count"] = counter
            self._write(record)
            return True

    def verify_totp_for_any_policy(
        self, code: str, *, credential_id: str | None = None, now: float | None = None
    ) -> bool:
        with self._lock:
            record = self._read()
            if record["mfa_policy"] != "passkey_totp_any":
                raise IdentityStoreError("TOTP alternative is not enabled.")
            if not isinstance(code, str) or not _TOTP_CODE.fullmatch(code):
                return False
            item = self._select_totp(record, credential_id)
            step = totp_step(item["secret"], code, item["last_totp_step"], now=now)
            if step is None:
                return False
            item["last_totp_step"] = step
            self._write(record)
            return True

    @staticmethod
    def _select_totp(record: dict, credential_id: str | None) -> dict:
        if credential_id is None:
            if len(record["totps"]) == 1:
                return record["totps"][0]
            raise ValueError("A TOTP credential must be selected.")
        for item in record["totps"]:
            if item["id"] == credential_id:
                return item
        raise ValueError("TOTP credential not found.")

    @staticmethod
    def _select_passkey(record: dict, credential_id: str | None) -> dict:
        if credential_id is None:
            if len(record["passkeys"]) == 1:
                return record["passkeys"][0]
            raise ValueError("A passkey credential must be selected.")
        for item in record["passkeys"]:
            if item["id"] == credential_id or item["credential_id"] == credential_id:
                return item
        raise ValueError("Passkey credential not found.")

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
            return self._select_totp(self._read(), None)["secret"]

    def contains_totp_secret(self, secret: str) -> bool:
        with self._lock:
            return any(
                hmac.compare_digest(item["secret"], secret)
                for item in self._read()["totps"]
            )
