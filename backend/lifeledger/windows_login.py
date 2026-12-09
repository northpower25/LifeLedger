"""Windows Hello, local key wrapping and TOTP login building blocks."""

from __future__ import annotations

from typing import Callable, TypeVar

from .hello_challenge import HelloChallenges
from .identity_store import IdentityStore
from .passkey_verification import PasskeyCeremonies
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
        passkey_response: dict | None = None,
        passkey_challenge: bytes | None = None,
        passkey_ceremonies: PasskeyCeremonies | None = None,
        passkey_credential_id: str | None = None,
        totp_credential_id: str | None = None,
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
        policy, passkey_id = (None, None)
        try:
            policy, passkey_id = self.identity.passkey_info()
        except RuntimeError:
            pass
        if policy is None:
            if code is None or not self.identity.verify_and_consume_totp(
                code, credential_id=totp_credential_id, now=now
            ):
                raise WindowsAuthenticationError("TOTP verification failed.")
        elif policy == "passkey_totp_any" and passkey_response is None:
            if code is None or not self.identity.verify_totp_for_any_policy(
                code, credential_id=totp_credential_id, now=now
            ):
                raise WindowsAuthenticationError("TOTP verification failed.")
        elif passkey_response is None:
            raise WindowsAuthenticationError("Passkey verification is required.")
        elif (
            passkey_challenge is None
            or passkey_ceremonies is None
            or passkey_id is None
            or not self.identity.verify_passkey_factors(
                passkey_response,
                challenge=passkey_challenge,
                ceremonies=passkey_ceremonies,
                purpose="login",
                code=code,
                now=now,
                credential_id=passkey_credential_id,
                totp_credential_id=totp_credential_id,
            )
        ):
            raise WindowsAuthenticationError("Passkey verification failed.")
        data_key = open_windows_dek_envelope(
            wrapping_key, binding["wrapped_dek"], self.identity.owner_id, credential_id
        )
        return issue_session(self.identity.owner_id, data_key)
