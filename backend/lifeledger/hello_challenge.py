"""Single-use challenge verification for a registered Windows Hello key."""

from __future__ import annotations

import secrets
import struct
import threading
import time
import uuid
from dataclasses import dataclass
from typing import Literal

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

_DOMAIN = b"LifeLedger Windows Hello proof v1\0"
_LIFETIME_SECONDS = 120
_MAX_PENDING = 256
Purpose = Literal["register", "login", "reauthenticate", "restore"]
SignatureAlgorithm = Literal["rsa-pkcs1-sha256", "rsa-pss-sha256"]


@dataclass(frozen=True)
class _PendingChallenge:
    owner_id: uuid.UUID
    credential_id: uuid.UUID
    purpose: Purpose
    public_key_der: bytes
    algorithm: SignatureAlgorithm
    binding: bytes
    expires_at: float


def _identity(value: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError("Invalid identity.") from exc


def _public_key(value: bytes) -> tuple[rsa.RSAPublicKey, bytes]:
    if not isinstance(value, bytes) or len(value) > 1024:
        raise ValueError("Invalid Windows Hello public key.")
    try:
        if value.startswith(b"RSA1"):
            if len(value) < 24:
                raise ValueError("Invalid CNG RSA public key.")
            magic, bits, exponent_size, modulus_size, prime1, prime2 = struct.unpack(
                "<IIIIII", value[:24]
            )
            if (
                magic != 0x31415352 or bits != 2048 or exponent_size not in (3, 4)
                or modulus_size != 256 or prime1 != 0 or prime2 != 0
                or len(value) != 24 + exponent_size + modulus_size
            ):
                raise ValueError("Unsupported CNG RSA public key.")
            exponent = int.from_bytes(value[24:24 + exponent_size], "big")
            modulus = int.from_bytes(value[24 + exponent_size:], "big")
            key = rsa.RSAPublicNumbers(exponent, modulus).public_key()
        else:
            key = serialization.load_der_public_key(value)
    except (ValueError, TypeError) as exc:
        raise ValueError("Invalid Windows Hello public key.") from exc
    if not isinstance(key, rsa.RSAPublicKey) or key.key_size != 2048:
        raise ValueError("Unsupported Windows Hello public key.")
    canonical = key.public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return key, canonical


class HelloChallenges:
    """Track challenges in memory; successful verification is not a session."""

    def __init__(self) -> None:
        self._pending: dict[bytes, _PendingChallenge] = {}
        self._lock = threading.Lock()

    def issue(
        self, owner_id: str, credential_id: str, purpose: Purpose, public_key_der: bytes,
        algorithm: SignatureAlgorithm, *, binding: bytes = b"",
    ) -> bytes:
        owner, credential = _identity(owner_id), _identity(credential_id)
        if purpose not in ("register", "login", "reauthenticate", "restore"):
            raise ValueError("Invalid challenge purpose.")
        if not isinstance(binding, bytes) or len(binding) > 64:
            raise ValueError("Invalid challenge binding.")
        if algorithm not in ("rsa-pkcs1-sha256", "rsa-pss-sha256"):
            raise ValueError("Unsupported Windows Hello signature algorithm.")
        _, canonical_key = _public_key(public_key_der)
        with self._lock:
            now = time.monotonic()
            self._pending = {
                challenge: record for challenge, record in self._pending.items()
                if record.expires_at > now
            }
            if len(self._pending) >= _MAX_PENDING:
                raise RuntimeError("Too many pending Windows Hello challenges.")
            challenge = _DOMAIN + owner.bytes + credential.bytes + secrets.token_bytes(32)
            self._pending[challenge] = _PendingChallenge(
                owner, credential, purpose, canonical_key, algorithm, binding, now + _LIFETIME_SECONDS
            )
        return challenge

    def verify(
        self, challenge: bytes, signature: bytes, owner_id: str, credential_id: str,
        purpose: Purpose, public_key_der: bytes, *, binding: bytes = b"",
    ) -> bool:
        if not isinstance(challenge, bytes):
            return False
        with self._lock:
            record = self._pending.pop(challenge, None)
        if record is None or record.expires_at <= time.monotonic():
            return False
        try:
            owner, credential = _identity(owner_id), _identity(credential_id)
            key, canonical_key = _public_key(public_key_der)
        except ValueError:
            return False
        if (
            owner != record.owner_id or credential != record.credential_id
            or purpose != record.purpose or canonical_key != record.public_key_der
            or not isinstance(binding, bytes) or not secrets.compare_digest(binding, record.binding)
            or not isinstance(signature, bytes) or len(signature) != 256
        ):
            return False
        try:
            scheme = (
                padding.PKCS1v15() if record.algorithm == "rsa-pkcs1-sha256"
                else padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=32)
            )
            key.verify(signature, challenge, scheme, hashes.SHA256())
        except InvalidSignature:
            return False
        return True
