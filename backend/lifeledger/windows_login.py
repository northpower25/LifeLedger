"""Windows Hello, local key wrapping and TOTP login building blocks."""

from __future__ import annotations

from typing import Callable, TypeVar

from .hello_challenge import HelloChallenges
from .identity_store import IdentityStore
from .windows_key_wrapper import open_windows_dek_envelope, open_windows_key

T = TypeVar("T")


class WindowsAuthenticationError(RuntimeError):
    """The Windows authentication factors were not successfully verified."""


class WindowsLogin:
    """Verify all factors before exposing the DEK to the session issuer."""

    def __init__(self, identity: IdentityStore, challenges: HelloChallenges):
        self.identity = identity
        self.challenges = challenges

    def challenge(self) -> tuple[str, bytes]:
        binding = self.identity.windows_binding()
        credential_id = binding["credential_id"]
        challenge = self.challenges.issue(
            self.identity.owner_id, credential_id, "login",
            binding["public_key"], binding["algorithm"],
        )
        return credential_id, challenge

    def authenticate(
        self, challenge: bytes, signature: bytes, code: str,
        issue_session: Callable[[str, bytes], T], *, now: float | None = None,
    ) -> T:
        binding = self.identity.windows_binding()
        credential_id = binding["credential_id"]
        if not self.challenges.verify(
            challenge, signature, self.identity.owner_id, credential_id, "login",
            binding["public_key"],
        ):
            raise WindowsAuthenticationError("Windows Hello verification failed.")
        wrapping_key = open_windows_key(
            binding["protected_key"], self.identity.owner_id, credential_id
        )
        if not self.identity.verify_and_consume(code, now=now):
            raise WindowsAuthenticationError("TOTP verification failed.")
        data_key = open_windows_dek_envelope(
            wrapping_key, binding["wrapped_dek"], self.identity.owner_id, credential_id
        )
        return issue_session(self.identity.owner_id, data_key)
