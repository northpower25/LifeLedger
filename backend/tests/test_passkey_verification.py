import hashlib
import os
import uuid
from dataclasses import replace

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from fido2.cose import ES256
from fido2.webauthn import (
    AttestationObject,
    AttestedCredentialData,
    AuthenticationResponse,
    AuthenticatorAssertionResponse,
    AuthenticatorAttestationResponse,
    AuthenticatorData,
    CollectedClientData,
    RegistrationResponse,
)

from lifeledger.passkey_verification import PasskeyCeremonies, verify_assertion, verify_registration

RP_ID = "localhost"
ORIGIN = "https://localhost"


def registration(
    key, challenge, *, origin=ORIGIN, flags=None, raw_id=b"credential",
    credential_id=None,
):
    public = ES256.from_cryptography_key(key.public_key())
    credential = AttestedCredentialData.create(
        bytes(16), credential_id or b"credential", public
    )
    if flags is None:
        flags = AuthenticatorData.FLAG.UP | AuthenticatorData.FLAG.UV | AuthenticatorData.FLAG.AT
    data = AuthenticatorData.create(hashlib.sha256(RP_ID.encode()).digest(), flags, 0, credential)
    client = CollectedClientData.create("webauthn.create", challenge, origin)
    return dict(RegistrationResponse(
        raw_id=raw_id, response=AuthenticatorAttestationResponse(
            client_data=client, attestation_object=AttestationObject.create("none", data, {})
        )
    ))


def assertion(
    key, challenge, *, origin=ORIGIN, flags=None, counter=1,
    cross_origin=False, raw_id=b"credential",
):
    if flags is None:
        flags = AuthenticatorData.FLAG.UP | AuthenticatorData.FLAG.UV
    data = AuthenticatorData.create(hashlib.sha256(RP_ID.encode()).digest(), flags, counter)
    client = CollectedClientData.create("webauthn.get", challenge, origin, cross_origin=cross_origin)
    signature = key.sign(data + client.hash, ec.ECDSA(hashes.SHA256()))
    return dict(AuthenticationResponse(
        raw_id=raw_id, response=AuthenticatorAssertionResponse(
            client_data=client, authenticator_data=data, signature=signature
        )
    ))


def test_registration_and_assertion_require_challenge_signature_and_user_verification():
    key = ec.generate_private_key(ec.SECP256R1())
    challenge = os.urandom(32)
    credential = verify_registration(registration(key, challenge), challenge=challenge, rp_id=RP_ID, origin=ORIGIN)
    login_challenge = os.urandom(32)
    response = assertion(key, login_challenge)
    assert verify_assertion(response, challenge=login_challenge, rp_id=RP_ID, origin=ORIGIN, credential=credential) == 1
    with pytest.raises(ValueError):
        verify_assertion(response, challenge=os.urandom(32), rp_id=RP_ID, origin=ORIGIN, credential=credential)
    with pytest.raises(ValueError):
        verify_assertion(assertion(ec.generate_private_key(ec.SECP256R1()), login_challenge), challenge=login_challenge, rp_id=RP_ID, origin=ORIGIN, credential=credential)
    with pytest.raises(ValueError):
        verify_assertion(assertion(key, login_challenge, flags=AuthenticatorData.FLAG.UP), challenge=login_challenge, rp_id=RP_ID, origin=ORIGIN, credential=credential)
    with pytest.raises(ValueError):
        verify_assertion(assertion(key, login_challenge, cross_origin=True), challenge=login_challenge, rp_id=RP_ID, origin=ORIGIN, credential=credential)


def test_registration_rejects_bad_origin_id_and_missing_user_verification():
    key = ec.generate_private_key(ec.SECP256R1())
    challenge = os.urandom(32)
    for response in (
        registration(key, challenge, origin="https://attacker.example"),
        registration(key, challenge, raw_id=b"another"),
        registration(key, challenge, flags=AuthenticatorData.FLAG.UP | AuthenticatorData.FLAG.AT),
    ):
        with pytest.raises(ValueError):
            verify_registration(response, challenge=challenge, rp_id=RP_ID, origin=ORIGIN)


def test_signature_counter_and_synced_zero_counter():
    key = ec.generate_private_key(ec.SECP256R1())
    challenge = os.urandom(32)
    credential = verify_registration(registration(key, challenge), challenge=challenge, rp_id=RP_ID, origin=ORIGIN)
    assert verify_assertion(assertion(key, challenge, counter=0), challenge=challenge, rp_id=RP_ID, origin=ORIGIN, credential=credential) == 0
    with pytest.raises(ValueError):
        verify_assertion(assertion(key, challenge, counter=1), challenge=challenge, rp_id=RP_ID, origin=ORIGIN, credential=replace(credential, sign_count=1))


def test_backup_flags_allow_synced_passkeys_but_not_inconsistent_state():
    key = ec.generate_private_key(ec.SECP256R1())
    challenge = os.urandom(32)
    flags = AuthenticatorData.FLAG
    credential = verify_registration(
        registration(key, challenge, flags=flags.UP | flags.UV | flags.AT | flags.BE | flags.BS),
        challenge=challenge, rp_id=RP_ID, origin=ORIGIN,
    )
    assert verify_assertion(
        assertion(key, challenge, flags=flags.UP | flags.UV | flags.BE | flags.BS, counter=0),
        challenge=challenge, rp_id=RP_ID, origin=ORIGIN, credential=credential,
    ) == 0
    with pytest.raises(ValueError):
        verify_assertion(
            assertion(key, challenge, flags=flags.UP | flags.UV | flags.BS),
            challenge=challenge, rp_id=RP_ID, origin=ORIGIN, credential=credential,
        )


def test_ceremony_requires_single_use_challenge_even_after_failed_verification():
    key = ec.generate_private_key(ec.SECP256R1())
    ceremonies = PasskeyCeremonies(rp_id=RP_ID, origin=ORIGIN)
    owner = str(uuid.uuid4())
    setup_challenge = ceremonies.issue(owner, "register", b"setup")
    credential = ceremonies.register(
        registration(key, setup_challenge), challenge=setup_challenge,
        owner_id=owner, binding=b"setup",
    )
    with pytest.raises(ValueError):
        ceremonies.register(
            registration(key, setup_challenge), challenge=setup_challenge,
            owner_id=owner, binding=b"setup",
        )
    login_challenge = ceremonies.issue(owner, "login", b"credential")
    with pytest.raises(ValueError):
        ceremonies.authenticate(
            assertion(key, login_challenge, origin="https://attacker.example"),
            challenge=login_challenge, owner_id=owner, purpose="login",
            binding=b"credential", credential=credential,
        )
    with pytest.raises(ValueError):
        ceremonies.authenticate(
            assertion(key, login_challenge), challenge=login_challenge,
            owner_id=owner, purpose="login", binding=b"credential", credential=credential,
        )


def test_invalid_rp_origin_pair_rejected():
    with pytest.raises(ValueError):
        PasskeyCeremonies(rp_id="example.com", origin="https://attacker.example")
