import os
import uuid

import pytest

from lifeledger.windows_key_wrapper import (
    WindowsKeyWrapperError,
    open_windows_key,
    protect_windows_key,
)


def test_windows_wrapper_rejects_invalid_inputs():
    owner = str(uuid.uuid4())
    credential = str(uuid.uuid4())
    with pytest.raises(ValueError, match="256-bit"):
        protect_windows_key(b"short", owner, credential)
    with pytest.raises(ValueError, match="UUID"):
        protect_windows_key(b"x" * 32, "invalid", credential)
    for wrapped in (b"", b"x" * 4097):
        with pytest.raises(ValueError, match="wrapper length"):
            open_windows_key(wrapped, owner, credential)


@pytest.mark.skipif(os.name == "nt", reason="Non-Windows fail-closed behavior")
def test_windows_wrapper_fails_closed_outside_windows():
    with pytest.raises(WindowsKeyWrapperError, match="unavailable"):
        protect_windows_key(b"x" * 32, str(uuid.uuid4()), str(uuid.uuid4()))


@pytest.mark.skipif(os.name != "nt", reason="Requires Windows DPAPI")
def test_windows_wrapper_roundtrip_and_context_integrity():
    owner = str(uuid.uuid4())
    credential = str(uuid.uuid4())
    key = os.urandom(32)
    wrapped = protect_windows_key(key, owner, credential)

    assert key not in wrapped
    assert open_windows_key(wrapped, owner, credential) == key
    for other_owner, other_credential in (
        (str(uuid.uuid4()), credential),
        (owner, str(uuid.uuid4())),
    ):
        with pytest.raises(WindowsKeyWrapperError):
            open_windows_key(wrapped, other_owner, other_credential)
    tampered = bytearray(wrapped)
    tampered[-1] ^= 1
    with pytest.raises(WindowsKeyWrapperError):
        open_windows_key(bytes(tampered), owner, credential)
