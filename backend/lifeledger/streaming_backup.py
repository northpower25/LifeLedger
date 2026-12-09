"""Streaming encrypted backup container for the database and document blobs."""

from __future__ import annotations

import io
import hmac
import os
import struct
import tarfile
import tempfile
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO, Iterator, Mapping

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from .crypto import b64decode, decrypt_bytes, decrypt_json, derive_key, encrypt_bytes, new_salt
from .database import (
    BACKUP_FORMAT_VERSION,
    LegacyDatabaseError,
    connect,
    verify_integrity,
)
from .document_blobs import MAX_DOCUMENT_BYTES, blob_path, verify_blob
from .sqlcipher_driver import sqlite

MAX_BACKUP_BYTES = 10 * 1024**3
MAX_BLOBS = 100_000
_BLOB_OVERHEAD = 128
_CHUNK = 1024 * 1024
_MAGIC = b"LLBACKUP"
_VERSION = int(BACKUP_FORMAT_VERSION)
_RECOVERY_VERSION = _VERSION + 1
_PREFIX = struct.Struct(">8sB16s16s12s")
_WRAPPED_KEY_SIZE = 60
_HEADER_SIZE = _PREFIX.size + _WRAPPED_KEY_SIZE
_TAG_SIZE = 16


class BackupIntegrityError(ValueError):
    """The backup is malformed, incomplete, or failed authentication."""


LOCAL_BLOB_URL_PREFIX = "urn:lifeledger:blob:"


def verify_backup_blob_set(database, data_key: bytes, blobs: Mapping[str, Path]) -> None:
    """Verify that the authenticated database and its encrypted blobs agree."""
    expected: set[str] = set()
    try:
        rows = database.execute("SELECT resource_id, payload FROM document_references")
        for resource_id, payload in rows:
            envelope = decrypt_json(
                data_key, payload, f"document_references:{resource_id}".encode()
            )
            resource = envelope["resource"]
            attachment = resource["content"][0]["attachment"]
            if "data" in attachment:
                raise BackupIntegrityError("Inline document data is not supported.")
            url = attachment.get("url")
            if not isinstance(url, str) or not url:
                raise BackupIntegrityError("Document attachment reference is missing.")
            if not url.startswith(LOCAL_BLOB_URL_PREFIX):
                continue
            identifier = url.removeprefix(LOCAL_BLOB_URL_PREFIX)
            if identifier in expected or identifier not in blobs:
                raise BackupIntegrityError("Missing or duplicate document blob.")
            if blobs[identifier] != blob_path(blobs[identifier].parent, identifier):
                raise BackupIntegrityError("Invalid document blob path.")
            size, digest = verify_blob(blobs[identifier].parent, data_key, identifier)
            expected_hash = b64decode(attachment["hash"])
            if (
                type(attachment.get("size")) is not int
                or attachment["size"] != size
                or len(expected_hash) != 32
                or not hmac.compare_digest(bytes.fromhex(digest), expected_hash)
            ):
                raise BackupIntegrityError("Document blob metadata does not match.")
            expected.add(identifier)
    except (InvalidTag, KeyError, TypeError, IndexError, AttributeError, ValueError) as exc:
        raise BackupIntegrityError("Invalid document blob reference or content.") from exc
    if expected != set(blobs):
        raise BackupIntegrityError("Backup contains unreferenced document blobs.")


def _backup_key(data_key: bytes, backup_id: bytes) -> bytes:
    if len(data_key) != 32:
        raise ValueError("A 256-bit data key is required.")
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=backup_id,
        info=b"LifeLedger streaming backup v3",
    ).derive(data_key)


def _recovery_wrapping_key(secret: bytes, backup_id: bytes) -> bytes:
    if not isinstance(secret, bytes) or len(secret) != 32:
        raise ValueError("A 256-bit backup recovery secret is required.")
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=backup_id,
        info=b"LifeLedger backup recovery wrapper v4",
    ).derive(secret)


class _EncryptWriter(io.RawIOBase):
    def __init__(self, target: BinaryIO, encryptor, written: int):
        self.target = target
        self.encryptor = encryptor
        self.written = written

    def writable(self) -> bool:
        return True

    def write(self, data: bytes) -> int:
        if self.written + len(data) + _TAG_SIZE > MAX_BACKUP_BYTES:
            raise ValueError("Backup size exceeds the configured limit.")
        encrypted = self.encryptor.update(data)
        self.target.write(encrypted)
        self.written += len(encrypted)
        return len(data)


class _DecryptReader(io.RawIOBase):
    def __init__(self, source: BinaryIO, decryptor, remaining: int):
        self.source = source
        self.decryptor = decryptor
        self.remaining = remaining
        self.buffer = bytearray()
        self.verified = False

    def readable(self) -> bool:
        return True

    def readinto(self, output) -> int:
        while len(self.buffer) < len(output) and self.remaining:
            block = self.source.read(min(_CHUNK, self.remaining))
            if not block:
                raise BackupIntegrityError("Truncated backup ciphertext.")
            self.remaining -= len(block)
            self.buffer.extend(self.decryptor.update(block))
        if not self.remaining and not self.verified:
            try:
                self.buffer.extend(self.decryptor.finalize())
            except InvalidTag as exc:
                raise BackupIntegrityError("Backup authentication failed.") from exc
            self.verified = True
        size = min(len(output), len(self.buffer))
        output[:size] = self.buffer[:size]
        del self.buffer[:size]
        return size


def _add_file(archive: tarfile.TarFile, name: str, path: Path) -> None:
    with path.open("rb") as source:
        size = os.fstat(source.fileno()).st_size
        if size <= 0:
            raise ValueError("Backup source is empty.")
        entry = tarfile.TarInfo(name)
        entry.mode = 0o600
        entry.size = size
        archive.addfile(entry, source)


def create_backup_file(
    destination: Path,
    passphrase: str,
    data_key: bytes,
    database: Path,
    blobs: Mapping[str, Path],
    *,
    recovery_secret: bytes | None = None,
) -> None:
    """Create a new encrypted archive without overwriting an existing file."""
    if not 14 <= len(passphrase) <= 256:
        raise ValueError("Invalid backup passphrase length.")
    if len(blobs) > MAX_BLOBS:
        raise ValueError("Too many document blobs.")
    identifier = uuid.uuid4().bytes
    salt = new_salt()
    nonce = os.urandom(12)
    version = _RECOVERY_VERSION if recovery_secret is not None else _VERSION
    prefix = _PREFIX.pack(_MAGIC, version, identifier, salt, nonce)
    wrapped = encrypt_bytes(derive_key(passphrase, salt), data_key, prefix)
    if len(wrapped) != _WRAPPED_KEY_SIZE:
        raise ValueError("Invalid data key.")
    header = prefix + wrapped
    if recovery_secret is not None:
        recovery_key = _recovery_wrapping_key(recovery_secret, identifier)
        header += encrypt_bytes(recovery_key, data_key, prefix + b"recovery")
    encryptor = Cipher(algorithms.AES(_backup_key(data_key, identifier)), modes.GCM(nonce)).encryptor()
    encryptor.authenticate_additional_data(header)
    complete = False
    with destination.open("xb") as target:
        try:
            target.write(header)
            writer = _EncryptWriter(target, encryptor, len(header))
            with tarfile.open(fileobj=writer, mode="w|", format=tarfile.GNU_FORMAT) as archive:
                _add_file(archive, "database", database)
                for blob_id, path in sorted(blobs.items()):
                    expected = blob_path(Path("."), blob_id).name
                    if path.stat().st_size > MAX_DOCUMENT_BYTES + _BLOB_OVERHEAD:
                        raise ValueError("Document blob exceeds the configured limit.")
                    _add_file(archive, f"blobs/{expected}", path)
            target.write(encryptor.finalize())
            target.write(encryptor.tag)
            target.flush()
            os.fsync(target.fileno())
            complete = True
        finally:
            if not complete:
                target.close()
                destination.unlink(missing_ok=True)


def _extract_stream(
    reader: _DecryptReader, directory: Path
) -> tuple[Path, dict[str, Path]]:
    database = directory / "database"
    blobs_dir = directory / "blobs"
    blobs_dir.mkdir()
    blobs: dict[str, Path] = {}
    seen_database = False
    with tarfile.open(fileobj=reader, mode="r|") as archive:
        for entry in archive:
            if not entry.isfile() or entry.size <= 0:
                raise BackupIntegrityError("Unsupported backup entry.")
            if entry.name == "database":
                if seen_database:
                    raise BackupIntegrityError("Duplicate backup database.")
                target = database
                seen_database = True
            elif entry.name.startswith("blobs/") and entry.name.endswith(".blob"):
                name = entry.name.removeprefix("blobs/").removesuffix(".blob")
                try:
                    target = blob_path(blobs_dir, name)
                except ValueError as exc:
                    raise BackupIntegrityError("Invalid document blob identity.") from exc
                if entry.name != f"blobs/{target.name}" or name in blobs:
                    raise BackupIntegrityError("Invalid or duplicate document blob.")
                if len(blobs) >= MAX_BLOBS or entry.size > MAX_DOCUMENT_BYTES + _BLOB_OVERHEAD:
                    raise BackupIntegrityError("Backup document limit exceeded.")
                blobs[name] = target
            else:
                raise BackupIntegrityError("Unsupported backup entry name.")
            source = archive.extractfile(entry)
            if source is None:
                raise BackupIntegrityError("Missing backup entry.")
            with source, target.open("xb") as output:
                remaining = entry.size
                while remaining:
                    block = source.read(min(_CHUNK, remaining))
                    if not block:
                        raise BackupIntegrityError("Truncated backup entry.")
                    output.write(block)
                    remaining -= len(block)
    while reader.read(_CHUNK):
        pass
    if not reader.verified or not seen_database:
        raise BackupIntegrityError("Incomplete backup.")
    return database, blobs


@contextmanager
def open_backup_file(
    path: Path, passphrase: str | None = None, *, recovery_secret: bytes | None = None
) -> Iterator[tuple[Path, dict[str, Path], bytes]]:
    """Authenticate the container before and after staging its encrypted entries."""
    if (passphrase is None) == (recovery_secret is None):
        raise BackupIntegrityError("Exactly one backup credential is required.")
    if passphrase is not None and not 14 <= len(passphrase) <= 256:
        raise BackupIntegrityError("Invalid backup passphrase.")
    if recovery_secret is not None and (
        not isinstance(recovery_secret, bytes) or len(recovery_secret) != 32
    ):
        raise BackupIntegrityError("Invalid backup recovery secret.")
    with path.open("rb") as source, tempfile.TemporaryDirectory(prefix="lifeledger-backup-v3-") as work:
        total_size = os.fstat(source.fileno()).st_size
        if not _HEADER_SIZE + _TAG_SIZE < total_size <= MAX_BACKUP_BYTES:
            raise BackupIntegrityError("Invalid backup size.")
        prefix = source.read(_PREFIX.size)
        if len(prefix) != _PREFIX.size:
            raise BackupIntegrityError("Truncated backup header.")
        magic, version, identifier, salt, nonce = _PREFIX.unpack(prefix)
        if magic != _MAGIC or version not in (_VERSION, _RECOVERY_VERSION):
            raise BackupIntegrityError("Unsupported backup format.")
        header_size = _HEADER_SIZE + (_WRAPPED_KEY_SIZE if version == _RECOVERY_VERSION else 0)
        if not header_size + _TAG_SIZE < total_size:
            raise BackupIntegrityError("Invalid backup size.")
        header = prefix + source.read(header_size - len(prefix))
        if len(header) != header_size:
            raise BackupIntegrityError("Truncated backup header.")
        try:
            if recovery_secret is not None:
                if version != _RECOVERY_VERSION:
                    raise BackupIntegrityError("Backup does not contain a recovery wrapper.")
                data_key = decrypt_bytes(
                    _recovery_wrapping_key(recovery_secret, identifier),
                    header[_HEADER_SIZE:],
                    prefix + b"recovery",
                )
            else:
                assert passphrase is not None
                data_key = decrypt_bytes(
                    derive_key(passphrase, salt), header[_PREFIX.size:_HEADER_SIZE], prefix
                )
        except (InvalidTag, ValueError) as exc:
            raise BackupIntegrityError("Invalid backup credentials or header.") from exc
        if len(data_key) != 32:
            raise BackupIntegrityError("Invalid backup key.")
        source.seek(-_TAG_SIZE, os.SEEK_END)
        tag = source.read(_TAG_SIZE)
        source.seek(header_size)
        ciphertext_size = total_size - header_size - _TAG_SIZE
        authenticator = Cipher(
            algorithms.AES(_backup_key(data_key, identifier)), modes.GCM(nonce, tag)
        ).decryptor()
        authenticator.authenticate_additional_data(header)
        remaining = ciphertext_size
        while remaining:
            block = source.read(min(_CHUNK, remaining))
            if not block:
                raise BackupIntegrityError("Truncated backup ciphertext.")
            authenticator.update(block)
            remaining -= len(block)
        try:
            authenticator.finalize()
        except InvalidTag as exc:
            raise BackupIntegrityError("Backup authentication failed.") from exc
        source.seek(header_size)
        decryptor = Cipher(
            algorithms.AES(_backup_key(data_key, identifier)), modes.GCM(nonce, tag)
        ).decryptor()
        decryptor.authenticate_additional_data(header)
        reader = _DecryptReader(source, decryptor, ciphertext_size)
        try:
            database, blobs = _extract_stream(reader, Path(work))
        except (tarfile.TarError, EOFError) as exc:
            raise BackupIntegrityError("Invalid backup container.") from exc
        yield database, blobs, data_key


@contextmanager
def open_verified_backup_file(
    path: Path, passphrase: str | None = None, *, recovery_secret: bytes | None = None
) -> Iterator[tuple[sqlite.Connection, dict[str, Path], bytes]]:
    """Verify the database and every referenced blob before exposing a backup."""
    with open_backup_file(path, passphrase, recovery_secret=recovery_secret) as (
        database_path, blobs, data_key
    ):
        database = None
        try:
            database = connect(database_path, data_key)
            verify_integrity(database)
            owners = database.execute("SELECT confirmed FROM identity_owner").fetchall()
            if len(owners) != 1 or owners[0]["confirmed"] != 1:
                raise BackupIntegrityError("Invalid backup owner.")
            verify_backup_blob_set(database, data_key, blobs)
        except (sqlite.Error, LegacyDatabaseError, OSError, ValueError) as exc:
            if database is not None:
                database.close()
            raise BackupIntegrityError("Invalid backup database or document set.") from exc
        try:
            yield database, blobs, data_key
        finally:
            database.close()
