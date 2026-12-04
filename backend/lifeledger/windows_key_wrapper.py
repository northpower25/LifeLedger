"""User-scoped Windows protection for an independently generated database key.

This primitive does not authenticate a LifeLedger user or issue a session.
"""

from __future__ import annotations

import ctypes
import hashlib
import os
import uuid
from ctypes import wintypes

from .crypto import decrypt_bytes, encrypt_bytes, new_data_key

_CONTEXT = b"LifeLedger Windows DEK wrapper v1\0"
_ENVELOPE_CONTEXT = b"LifeLedger Windows DEK envelope v1\0"
_CRYPTPROTECT_UI_FORBIDDEN = 0x1
_MAX_WRAPPER_BYTES = 4096


class WindowsKeyWrapperError(RuntimeError):
    """Windows key protection failed or is unavailable."""


class _DataBlob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]


def _entropy(owner_id: str, credential_id: str) -> bytes:
    try:
        owner = uuid.UUID(owner_id)
        credential = uuid.UUID(credential_id)
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError("Owner and credential IDs must be UUIDs.") from exc
    return hashlib.sha256(_CONTEXT + owner.bytes + credential.bytes).digest()


def _blob(value: bytes) -> tuple[_DataBlob, ctypes.Array]:
    buffer = ctypes.create_string_buffer(value, len(value))
    blob = _DataBlob(
        len(value), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte))
    )
    return blob, buffer


def _transform(value: bytes, entropy: bytes, *, protect: bool) -> bytes:
    if os.name != "nt":
        raise WindowsKeyWrapperError("Windows user-scoped key protection is unavailable.")

    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    blob_pointer = ctypes.POINTER(_DataBlob)
    crypt32.CryptProtectData.argtypes = [
        blob_pointer, wintypes.LPCWSTR, blob_pointer, ctypes.c_void_p,
        ctypes.c_void_p, wintypes.DWORD, blob_pointer,
    ]
    crypt32.CryptProtectData.restype = wintypes.BOOL
    crypt32.CryptUnprotectData.argtypes = [
        blob_pointer, ctypes.POINTER(wintypes.LPWSTR), blob_pointer, ctypes.c_void_p,
        ctypes.c_void_p, wintypes.DWORD, blob_pointer,
    ]
    crypt32.CryptUnprotectData.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p

    source, source_buffer = _blob(value)
    entropy_blob, entropy_buffer = _blob(entropy)
    result = _DataBlob()
    try:
        operation = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
        if not operation(
            ctypes.byref(source), None, ctypes.byref(entropy_blob), None, None,
            _CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(result),
        ):
            error = ctypes.get_last_error()
            raise WindowsKeyWrapperError("Windows key protection failed.") from ctypes.WinError(error)
        return ctypes.string_at(result.pbData, result.cbData)
    finally:
        ctypes.memset(source_buffer, 0, len(source_buffer))
        ctypes.memset(entropy_buffer, 0, len(entropy_buffer))
        if result.pbData:
            ctypes.memset(result.pbData, 0, result.cbData)
            kernel32.LocalFree(result.pbData)


def protect_windows_key(data_key: bytes, owner_id: str, credential_id: str) -> bytes:
    """Protect a DEK for the current Windows user, bound to owner and credential."""
    if not isinstance(data_key, bytes) or len(data_key) != 32:
        raise ValueError("A 256-bit data key is required.")
    wrapped = _transform(data_key, _entropy(owner_id, credential_id), protect=True)
    if not 0 < len(wrapped) <= _MAX_WRAPPER_BYTES:
        raise WindowsKeyWrapperError("Invalid Windows key wrapper length.")
    return wrapped


def open_windows_key(wrapped: bytes, owner_id: str, credential_id: str) -> bytes:
    """Open a wrapper; a successful result is not authentication."""
    if not isinstance(wrapped, bytes) or not 0 < len(wrapped) <= _MAX_WRAPPER_BYTES:
        raise ValueError("Invalid Windows key wrapper length.")
    data_key = _transform(wrapped, _entropy(owner_id, credential_id), protect=False)
    if len(data_key) != 32:
        raise WindowsKeyWrapperError("Invalid unwrapped data key length.")
    return data_key


def create_windows_dek_envelope(
    data_key: bytes, owner_id: str, credential_id: str
) -> tuple[bytes, bytes]:
    """Protect an independent wrapping key and wrap the DEK under that key."""
    if not isinstance(data_key, bytes) or len(data_key) != 32:
        raise ValueError("A 256-bit data key is required.")
    associated_data = _ENVELOPE_CONTEXT + _entropy(owner_id, credential_id)
    wrapping_key = new_data_key()
    protected_key = protect_windows_key(wrapping_key, owner_id, credential_id)
    return protected_key, encrypt_bytes(wrapping_key, data_key, associated_data)


def open_windows_dek_envelope(
    wrapping_key: bytes, wrapped_dek: bytes, owner_id: str, credential_id: str
) -> bytes:
    """Open the DEK envelope; the caller must independently verify all factors."""
    if not isinstance(wrapping_key, bytes) or len(wrapping_key) != 32:
        raise ValueError("A 256-bit wrapping key is required.")
    if not isinstance(wrapped_dek, bytes) or len(wrapped_dek) != 60:
        raise ValueError("Invalid DEK envelope length.")
    associated_data = _ENVELOPE_CONTEXT + _entropy(owner_id, credential_id)
    data_key = decrypt_bytes(wrapping_key, wrapped_dek, associated_data)
    if len(data_key) != 32:
        raise WindowsKeyWrapperError("Invalid unwrapped data key length.")
    return data_key
