import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest

from lifeledger.passkey_challenge import PasskeyChallenges


@pytest.mark.parametrize("changed", ["owner", "purpose", "binding"])
def test_wrong_context_consumes_challenge(changed):
    challenges = PasskeyChallenges()
    owner = str(uuid.uuid4())
    challenge = challenges.issue(owner, "login", b"credential")
    other_owner = str(uuid.uuid4()) if changed == "owner" else owner
    purpose = "register" if changed == "purpose" else "login"
    binding = b"other" if changed == "binding" else b"credential"
    assert not challenges.consume(challenge, other_owner, purpose, binding)
    assert not challenges.consume(challenge, owner, "login", b"credential")


def test_expiration_and_restart_invalidate_challenge(monkeypatch):
    now = [100.0]
    monkeypatch.setattr("lifeledger.passkey_challenge.time.monotonic", lambda: now[0])
    challenges = PasskeyChallenges()
    owner = str(uuid.uuid4())
    challenge = challenges.issue(owner, "register", b"pending-setup")
    assert not PasskeyChallenges().consume(challenge, owner, "register", b"pending-setup")
    now[0] += 120
    assert not challenges.consume(challenge, owner, "register", b"pending-setup")


def test_challenge_is_consumed_once_even_with_concurrent_requests():
    challenges = PasskeyChallenges()
    owner = str(uuid.uuid4())
    challenge = challenges.issue(owner, "login", b"credential")
    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(executor.map(
            lambda _: challenges.consume(challenge, owner, "login", b"credential"),
            range(16),
        ))
    assert results.count(True) == 1
