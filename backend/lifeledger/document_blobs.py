"""Encrypted local document objects and experimental portable ciphertext."""

from __future__ import annotations

import hashlib
import os
import struct
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

MAX_DOCUMENT_BYTES = 100 * 1024 * 1024
_BLOCK_SIZE = 1024 * 1024
_MAGIC = b"LLDOCBLB"
_VERSION = 1
_HEADER = struct.Struct(">8sB16sQ12s")
_TAG_SIZE = 16
_TRANSFER_MAGIC = b"LLDOCTX1"
_TRANSFER_HEADER = struct.Struct(">8sB16sQ12s")
_TRANSFER_VERSION = 1


class BlobIntegrityError(ValueError):
    """A blob is missing, malformed, or failed authentication."""


def _blob_id(value: str) -> uuid.UUID:
    identifier = uuid.UUID(value)
    if str(identifier) != value:
        raise ValueError("Invalid blob identifier.")
    return identifier


def _key(data_key: bytes, identifier: uuid.UUID) -> bytes:
    if len(data_key) != 32:
        raise ValueError("Document encryption requires a 256-bit data key.")
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=identifier.bytes,
        info=b"LifeLedger local document blob v1",
    ).derive(data_key)


def blob_path(directory: Path, blob_id: str) -> Path:
    return directory / f"{_blob_id(blob_id)}.blob"


def _local_decryptor(source: BinaryIO, identifier: uuid.UUID, data_key: bytes):
    header = source.read(_HEADER.size)
    if len(header) != _HEADER.size:
        raise BlobIntegrityError("Invalid document blob header.")
    magic, version, stored_id, size, nonce = _HEADER.unpack(header)
    if (
        magic != _MAGIC
        or version != _VERSION
        or stored_id != identifier.bytes
        or not 0 < size <= MAX_DOCUMENT_BYTES
        or os.fstat(source.fileno()).st_size != _HEADER.size + size + _TAG_SIZE
    ):
        raise BlobIntegrityError("Invalid document blob metadata.")
    source.seek(-_TAG_SIZE, os.SEEK_END)
    tag = source.read(_TAG_SIZE)
    source.seek(_HEADER.size)
    decryptor = Cipher(algorithms.AES(_key(data_key, identifier)), modes.GCM(nonce, tag)).decryptor()
    decryptor.authenticate_additional_data(header)
    return size, decryptor


def write_blob(
    directory: Path, data_key: bytes, source: BinaryIO, size: int
) -> tuple[str, str]:
    """Write an immutable ciphertext blob and return its opaque ID and SHA-256."""
    if not 0 < size <= MAX_DOCUMENT_BYTES:
        raise ValueError("Document size is out of range.")
    identifier = uuid.uuid4()
    nonce = os.urandom(12)
    header = _HEADER.pack(_MAGIC, _VERSION, identifier.bytes, size, nonce)
    encryptor = Cipher(algorithms.AES(_key(data_key, identifier)), modes.GCM(nonce)).encryptor()
    encryptor.authenticate_additional_data(header)
    digest = hashlib.sha256()
    directory.mkdir(parents=True, exist_ok=True)
    path = blob_path(directory, str(identifier))
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    descriptor = os.open(path, flags, 0o600)
    complete = False
    try:
        with os.fdopen(descriptor, "wb") as target:
            target.write(header)
            remaining = size
            while remaining:
                block = source.read(min(_BLOCK_SIZE, remaining))
                if not block:
                    raise ValueError("Document is shorter than its declared size.")
                if len(block) > remaining:
                    raise ValueError("Document is longer than its declared size.")
                digest.update(block)
                target.write(encryptor.update(block))
                remaining -= len(block)
            if source.read(1):
                raise ValueError("Document is longer than its declared size.")
            target.write(encryptor.finalize())
            target.write(encryptor.tag)
            target.flush()
            os.fsync(target.fileno())
        complete = True
    finally:
        if not complete:
            path.unlink(missing_ok=True)
    return str(identifier), digest.hexdigest()


def _read_blob(
    directory: Path, data_key: bytes, blob_id: str, *, return_content: bool
) -> tuple[int, str, bytes | None]:
    identifier = _blob_id(blob_id)
    path = blob_path(directory, blob_id)
    try:
        with path.open("rb") as source:
            size, decryptor = _local_decryptor(source, identifier, data_key)
            plaintext = bytearray() if return_content else None
            digest = hashlib.sha256()
            remaining = size
            while remaining:
                block = source.read(min(_BLOCK_SIZE, remaining))
                if not block:
                    raise BlobIntegrityError("Truncated document blob.")
                decrypted = decryptor.update(block)
                digest.update(decrypted)
                if plaintext is not None:
                    plaintext.extend(decrypted)
                remaining -= len(block)
            final = decryptor.finalize()
            digest.update(final)
            if plaintext is not None:
                plaintext.extend(final)
            return size, digest.hexdigest(), bytes(plaintext) if plaintext is not None else None
    except InvalidTag as exc:
        raise BlobIntegrityError("Document blob authentication failed.") from exc
    except FileNotFoundError as exc:
        raise BlobIntegrityError("Document blob is missing.") from exc


def verify_blob(directory: Path, data_key: bytes, blob_id: str) -> tuple[int, str]:
    """Verify a blob in bounded memory and return its authenticated size and SHA-256."""
    size, digest, _ = _read_blob(directory, data_key, blob_id, return_content=False)
    return size, digest


def read_blob(directory: Path, data_key: bytes, blob_id: str) -> bytes:
    """Authenticate the complete blob before returning its plaintext."""
    _, _, content = _read_blob(directory, data_key, blob_id, return_content=True)
    assert content is not None
    return content


@dataclass(frozen=True)
class TransferBlob:
    object_id: str
    size: int
    sha256: str
    key: bytes = field(repr=False)


def export_transfer_blob(
    local_directory: Path, data_key: bytes, blob_id: str, transfer_directory: Path,
) -> TransferBlob:
    """Re-encrypt a local blob under a fresh transfer key without plaintext files.

    The returned key and digest are secret metadata and must only be sent over
    an authenticated encrypted channel. This function does not publish an event.
    """
    identifier = _blob_id(blob_id)
    source_path = blob_path(local_directory, blob_id)
    try:
        source = source_path.open("rb")
    except FileNotFoundError as exc:
        raise BlobIntegrityError("Document blob is missing.") from exc
    with source:
        size, decryptor = _local_decryptor(source, identifier, data_key)
        object_id = uuid.uuid4()
        transfer_key, nonce = os.urandom(32), os.urandom(12)
        header = _TRANSFER_HEADER.pack(_TRANSFER_MAGIC, _TRANSFER_VERSION, object_id.bytes, size, nonce)
        encryptor = Cipher(algorithms.AES(transfer_key), modes.GCM(nonce)).encryptor()
        encryptor.authenticate_additional_data(header)
        transfer_directory.mkdir(parents=True, exist_ok=True)
        target_path = blob_path(transfer_directory, str(object_id))
        descriptor = os.open(target_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        complete = False
        digest = hashlib.sha256()
        try:
            with os.fdopen(descriptor, "wb") as target:
                target.write(header)
                remaining = size
                while remaining:
                    block = source.read(min(_BLOCK_SIZE, remaining))
                    if not block:
                        raise BlobIntegrityError("Truncated document blob.")
                    plaintext = decryptor.update(block)
                    digest.update(plaintext)
                    target.write(encryptor.update(plaintext))
                    remaining -= len(block)
                final = decryptor.finalize()
                digest.update(final)
                target.write(encryptor.update(final))
                target.write(encryptor.finalize())
                target.write(encryptor.tag)
                target.flush()
                os.fsync(target.fileno())
            complete = True
        except InvalidTag as exc:
            raise BlobIntegrityError("Document blob authentication failed.") from exc
        finally:
            if not complete:
                target_path.unlink(missing_ok=True)
        return TransferBlob(str(object_id), size, digest.hexdigest(), transfer_key)


class _VerifiedTransferReader:
    def __init__(self, source: BinaryIO, decryptor, size: int):
        self.source = source
        self.decryptor = decryptor
        self.remaining = size
        self.verified = False

    def read(self, size: int) -> bytes:
        if self.remaining:
            block = self.source.read(min(size, self.remaining))
            if not block:
                raise BlobIntegrityError("Truncated transfer blob.")
            self.remaining -= len(block)
            return self.decryptor.update(block)
        if not self.verified:
            try:
                final = self.decryptor.finalize()
            except InvalidTag as exc:
                raise BlobIntegrityError("Transfer blob authentication failed.") from exc
            self.verified = True
            return final
        return b""


def import_transfer_blob(
    transfer_path: Path, transfer: TransferBlob, local_directory: Path, data_key: bytes,
) -> tuple[str, str]:
    """Authenticate and re-encrypt an object with the recipient's local key."""
    identifier = _blob_id(transfer.object_id)
    if (
        not isinstance(transfer.key, bytes)
        or len(transfer.key) != 32
        or type(transfer.size) is not int
        or not 0 < transfer.size <= MAX_DOCUMENT_BYTES
        or not isinstance(transfer.sha256, str)
        or len(transfer.sha256) != 64
        or any(c not in "0123456789abcdef" for c in transfer.sha256)
    ):
        raise ValueError("Invalid transfer blob metadata.")
    try:
        source = transfer_path.open("rb")
    except FileNotFoundError as exc:
        raise BlobIntegrityError("Transfer blob is missing.") from exc
    with source:
        header = source.read(_TRANSFER_HEADER.size)
        if len(header) != _TRANSFER_HEADER.size:
            raise BlobIntegrityError("Invalid transfer blob header.")
        magic, version, stored_id, size, nonce = _TRANSFER_HEADER.unpack(header)
        if (
            magic != _TRANSFER_MAGIC or version != _TRANSFER_VERSION
            or stored_id != identifier.bytes or size != transfer.size
            or os.fstat(source.fileno()).st_size != _TRANSFER_HEADER.size + size + _TAG_SIZE
        ):
            raise BlobIntegrityError("Invalid transfer blob metadata.")
        source.seek(-_TAG_SIZE, os.SEEK_END)
        tag = source.read(_TAG_SIZE)
        source.seek(_TRANSFER_HEADER.size)
        decryptor = Cipher(algorithms.AES(transfer.key), modes.GCM(nonce, tag)).decryptor()
        decryptor.authenticate_additional_data(header)
        local_id, digest = write_blob(local_directory, data_key, _VerifiedTransferReader(source, decryptor, size), size)
        if digest != transfer.sha256:
            blob_path(local_directory, local_id).unlink(missing_ok=True)
            raise BlobIntegrityError("Transfer blob digest mismatch.")
        return local_id, digest
