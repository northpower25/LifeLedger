import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

import lifeledger.hello_challenge as module
from lifeledger.hello_challenge import HelloChallenges


@pytest.fixture
def hello_key():
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public = private.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return private, public


def test_challenge_success_is_bound_and_single_use(hello_key):
    private, public = hello_key
    owner, credential = str(uuid.uuid4()), str(uuid.uuid4())
    challenges = HelloChallenges()
    challenge = challenges.issue(owner, credential, "login", public, "rsa-pkcs1-sha256")
    signature = private.sign(challenge, padding.PKCS1v15(), hashes.SHA256())
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(
            lambda _: challenges.verify(challenge, signature, owner, credential, "login", public),
            range(2),
        ))
    assert sorted(results) == [False, True]


def test_challenge_rejects_mismatch_and_consumes_failed_attempt(hello_key):
    private, public = hello_key
    owner, credential = str(uuid.uuid4()), str(uuid.uuid4())
    challenges = HelloChallenges()
    for changed in ("owner", "credential", "purpose", "signature"):
        challenge = challenges.issue(owner, credential, "login", public, "rsa-pkcs1-sha256")
        signature = private.sign(challenge, padding.PKCS1v15(), hashes.SHA256())
        assert not challenges.verify(
            challenge,
            bytes(256) if changed == "signature" else signature,
            str(uuid.uuid4()) if changed == "owner" else owner,
            str(uuid.uuid4()) if changed == "credential" else credential,
            "register" if changed == "purpose" else "login",
            public,
        )
        assert not challenges.verify(challenge, signature, owner, credential, "login", public)


def test_expired_challenge_and_invalid_key_fail_closed(hello_key, monkeypatch):
    private, public = hello_key
    owner, credential = str(uuid.uuid4()), str(uuid.uuid4())
    clock = [1000.0]
    monkeypatch.setattr(module.time, "monotonic", lambda: clock[0])
    challenges = HelloChallenges()
    with pytest.raises(ValueError):
        challenges.issue(owner, credential, "login", b"invalid", "rsa-pkcs1-sha256")
    challenge = challenges.issue(owner, credential, "login", public, "rsa-pkcs1-sha256")
    signature = private.sign(challenge, padding.PKCS1v15(), hashes.SHA256())
    clock[0] += 120
    assert not challenges.verify(challenge, signature, owner, credential, "login", public)


def test_pss_signature_requires_registered_algorithm(hello_key):
    private, public = hello_key
    owner, credential = str(uuid.uuid4()), str(uuid.uuid4())
    challenges = HelloChallenges()
    challenge = challenges.issue(owner, credential, "login", public, "rsa-pss-sha256")
    pss = padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=32)
    signature = private.sign(challenge, pss, hashes.SHA256())
    assert challenges.verify(challenge, signature, owner, credential, "login", public)
    challenge = challenges.issue(owner, credential, "login", public, "rsa-pkcs1-sha256")
    signature = private.sign(challenge, pss, hashes.SHA256())
    assert not challenges.verify(challenge, signature, owner, credential, "login", public)


def test_challenge_rejects_replaced_key(hello_key):
    private, public = hello_key
    owner, credential = str(uuid.uuid4()), str(uuid.uuid4())
    challenges = HelloChallenges()
    challenge = challenges.issue(owner, credential, "login", public, "rsa-pkcs1-sha256")
    signature = private.sign(challenge, padding.PKCS1v15(), hashes.SHA256())
    replacement = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    replacement_public = replacement.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    assert not challenges.verify(
        challenge, signature, owner, credential, "login", replacement_public
    )
