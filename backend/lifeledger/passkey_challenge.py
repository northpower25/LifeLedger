"""Short-lived, single-use WebAuthn challenges bound to an identity and operation."""

from __future__ import annotations

import secrets
import threading
import time
import uuid
from dataclasses import dataclass
from typing import Literal

Purpose = Literal["register", "login", "reauthenticate"]
_LIFETIME_SECONDS = 120
_MAX_PENDING = 256


@dataclass(frozen=True)
class _PendingChallenge:
    owner_id: uuid.UUID
    purpose: Purpose
    binding: bytes
    expires_at: float


class PasskeyChallenges:
    """Track challenges until consumed, expired, or the process is restarted."""

    def __init__(self) -> None:
        self._pending: dict[bytes, _PendingChallenge] = {}
        self._lock = threading.Lock()

    def issue(self, owner_id: str, purpose: Purpose, binding: bytes) -> bytes:
        owner = uuid.UUID(owner_id)
        if purpose not in ("register", "login", "reauthenticate"):
            raise ValueError("Invalid challenge purpose.")
        if not isinstance(binding, bytes) or not 1 <= len(binding) <= 1024:
            raise ValueError("Invalid challenge binding.")
        with self._lock:
            now = time.monotonic()
            self._pending = {
                challenge: pending for challenge, pending in self._pending.items()
                if pending.expires_at > now
            }
            if len(self._pending) >= _MAX_PENDING:
                raise RuntimeError("Too many pending passkey challenges.")
            challenge = secrets.token_bytes(32)
            while challenge in self._pending:
                challenge = secrets.token_bytes(32)
            self._pending[challenge] = _PendingChallenge(
                owner, purpose, binding, now + _LIFETIME_SECONDS
            )
        return challenge

    def consume(self, challenge: bytes, owner_id: str, purpose: Purpose, binding: bytes) -> bool:
        if not isinstance(challenge, bytes):
            return False
        with self._lock:
            pending = self._pending.pop(challenge, None)
        if pending is None or pending.expires_at <= time.monotonic():
            return False
        try:
            owner = uuid.UUID(owner_id)
        except (ValueError, TypeError, AttributeError):
            return False
        return (
            owner == pending.owner_id
            and purpose == pending.purpose
            and isinstance(binding, bytes)
            and secrets.compare_digest(binding, pending.binding)
        )
