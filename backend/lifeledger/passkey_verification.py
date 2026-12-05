"""WebAuthn verification primitives; not a registration or login endpoint.

The caller must bind each unpredictable challenge to an owner and operation,
enforce its expiry and single use, and persist the returned credential state
before enabling the credential or issuing a session.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal, Mapping

from fido2.rpid import verify_rp_id
from fido2.server import Fido2Server
from fido2.utils import websafe_encode
from fido2.webauthn import (
    AttestedCredentialData,
    AuthenticationResponse,
    PublicKeyCredentialRpEntity,
    RegistrationResponse,
    UserVerificationRequirement,
)

from .passkey_challenge import PasskeyChallenges, Purpose


@dataclass(frozen=True)
class PasskeyCredential:
    data: bytes
    sign_count: int
    backup_eligible: bool


def _server(rp_id: str, origin: str) -> Fido2Server:
    if not verify_rp_id(rp_id, origin):
        raise ValueError("Invalid RP ID or origin.")
    return Fido2Server(
        PublicKeyCredentialRpEntity(id=rp_id, name="LifeLedger"),
        verify_origin=lambda actual: actual == origin,
    )


def _state(challenge: bytes) -> dict[str, Any]:
    if not isinstance(challenge, bytes) or len(challenge) != 32:
        raise ValueError("A 32-byte challenge is required.")
    return {
        "challenge": websafe_encode(challenge),
        "user_verification": UserVerificationRequirement.REQUIRED,
    }


def verify_registration(
    response: Mapping[str, Any], *, challenge: bytes, rp_id: str, origin: str
) -> PasskeyCredential:
    registration = RegistrationResponse.from_dict(response)
    if registration.response.client_data.cross_origin is not False:
        raise ValueError("Cross-origin registration is not allowed.")
    if registration.response.attestation_object.auth_data.credential_data is None:
        raise ValueError("Registration credential data is missing.")
    auth_data = _server(rp_id, origin).register_complete(_state(challenge), registration)
    credential = auth_data.credential_data
    if credential is None or credential.credential_id != registration.raw_id:
        raise ValueError("Registration credential ID mismatch.")
    if auth_data.is_backed_up() and not auth_data.is_backup_eligible():
        raise ValueError("Invalid backup state.")
    return PasskeyCredential(bytes(credential), auth_data.counter, auth_data.is_backup_eligible())


def verify_assertion(
    response: Mapping[str, Any], *, challenge: bytes, rp_id: str, origin: str,
    credential: PasskeyCredential,
) -> int:
    assertion = AuthenticationResponse.from_dict(response)
    if assertion.response.client_data.cross_origin is not False:
        raise ValueError("Cross-origin authentication is not allowed.")
    saved = AttestedCredentialData(credential.data)
    auth_data = assertion.response.authenticator_data
    _server(rp_id, origin).authenticate_complete(_state(challenge), [saved], assertion)
    if auth_data.is_backup_eligible() != credential.backup_eligible:
        raise ValueError("Passkey backup eligibility changed.")
    if auth_data.is_backed_up() and not auth_data.is_backup_eligible():
        raise ValueError("Invalid backup state.")
    if (credential.sign_count or auth_data.counter) and auth_data.counter <= credential.sign_count:
        raise ValueError("Passkey signature counter did not increase.")
    return auth_data.counter


class PasskeyCeremonies:
    """Bind verification to a single-use challenge; this does not issue sessions."""

    def __init__(self, *, rp_id: str, origin: str) -> None:
        _server(rp_id, origin)
        self.rp_id = rp_id
        self.origin = origin
        self._challenges = PasskeyChallenges()

    def issue(self, owner_id: str, purpose: Purpose, binding: bytes) -> bytes:
        return self._challenges.issue(owner_id, purpose, binding)

    def register(
        self, response: Mapping[str, Any], *, challenge: bytes, owner_id: str,
        binding: bytes,
    ) -> PasskeyCredential:
        if not self._challenges.consume(challenge, owner_id, "register", binding):
            raise ValueError("Invalid or expired passkey challenge.")
        return verify_registration(
            response, challenge=challenge, rp_id=self.rp_id, origin=self.origin,
        )

    def authenticate(
        self, response: Mapping[str, Any], *, challenge: bytes, owner_id: str,
        purpose: Literal["login", "reauthenticate"], binding: bytes,
        credential: PasskeyCredential,
    ) -> int:
        if purpose not in ("login", "reauthenticate"):
            raise ValueError("Invalid authentication purpose.")
        if not self._challenges.consume(challenge, owner_id, purpose, binding):
            raise ValueError("Invalid or expired passkey challenge.")
        return verify_assertion(
            response, challenge=challenge, rp_id=self.rp_id, origin=self.origin,
            credential=credential,
        )
