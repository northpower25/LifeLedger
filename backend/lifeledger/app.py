"""FastAPI service for the synthetic-data-only offline vertical slice."""

import hashlib
import hmac
import io
import json
import logging
import os
import re
import base64
import secrets
import shutil
import tempfile
import threading
import time
import unicodedata
import uuid
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from functools import wraps
from pathlib import Path
from types import SimpleNamespace
from typing import Annotated, Any, Callable, Iterator, Literal, ParamSpec, TypeVar

import pyotp
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fido2.webauthn import AttestedCredentialData
from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints
from starlette.concurrency import run_in_threadpool

from .crypto import (
    ARGON2_MEMORY_KIB,
    ARGON2_PARALLELISM,
    ARGON2_TIME_COST,
    b64decode,
    b64encode,
    derive_backup_object_key,
    decrypt_bytes,
    decrypt_json,
    derive_key,
    encrypt_bytes,
    encrypt_json,
    hash_password,
    new_data_key,
    new_salt,
    verify_password,
)
from .database import (
    BACKUP_FORMAT_VERSION,
    CRYPTO_VERSION,
    DatabaseBootstrapError,
    IDENTITY_VERSION,
    LegacyDatabaseError,
    SCHEMA_VERSION,
    bootstrap_path,
    connect as connect_encrypted,
    connection as encrypted_connection,
    create_database_key_wrapper,
    has_plaintext_sqlite_header,
    initialize as initialize_database,
    read_bootstrap_status,
    read_bootstrap_credential_kind,
    read_bootstrap_mfa_policy,
    read_additional_password_wrapper,
    read_bootstrap_owner_id as _bootstrap_owner_id,
    transaction as encrypted_transaction,
    unlock_database_key,
    verify_integrity,
    write_bootstrap,
)
from .database_lock import DatabaseStateLock
from .document_blobs import (
    MAX_DOCUMENT_BYTES as MAX_BLOB_DOCUMENT_BYTES,
    BlobIntegrityError,
    blob_path,
    read_blob,
    write_blob,
)
from .streaming_backup import (
    BackupIntegrityError,
    LOCAL_BLOB_URL_PREFIX,
    create_backup_file,
    open_verified_backup_file,
    verify_backup_blob_set,
)
from .fhir_import import (
    ImportProblem,
    import_source_hash,
    normalize_resource,
    parse_document,
)
from .sqlcipher_test import SqlcipherTestError, run_sqlcipher_test
from .sqlcipher_driver import sqlite
from .totp import totp_step as _totp_step
from .hello_challenge import HelloChallenges
from .identity_store import IdentityStore, IdentityStoreError
from .passkey_verification import PasskeyCeremonies, PasskeyCredential
from . import nostr_sync
from .windows_key_wrapper import (
    WindowsKeyWrapperError,
    create_windows_dek_envelope,
)
from .windows_login import WindowsAuthenticationError, WindowsLogin

PHONE_PATTERN = re.compile(r"^\+?[0-9 ()\-]{3,30}$")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ISO_COUNTRY_CODES = frozenset(
    "AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ "
    "BL BM BN BO BQ BR BS BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR "
    "CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR "
    "GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU "
    "ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY KZ "
    "LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ "
    "MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF "
    "PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI "
    "SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR "
    "TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW"
    .split()
)


def _patient_dto(resource: dict[str, Any]) -> dict[str, Any]:
    names = resource.get("name", [])
    official = next((name["text"] for name in names if name.get("use") == "official"), "")
    previous = [name["text"] for name in names if name.get("use") == "old"]
    return {
        "id": resource["id"],
        "active": resource.get("active", True),
        "current_name": official,
        "previous_names": previous,
        "birth_date": resource["birthDate"],
        "gender": resource["gender"],
        "telecom": resource.get("telecom", []),
        "addresses": resource.get("address", []),
    }


def _build_patient_resource(request: "PatientCreate", patient_id: str) -> dict[str, Any]:
    try:
        birth_date = date.fromisoformat(request.birth_date)
    except ValueError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid_birth_date"
        ) from exc
    today = datetime.now(timezone.utc).date()
    if birth_date > today:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "future_birth_date")
    telecom = [contact.model_dump(exclude_none=True) for contact in request.telecom]
    addresses = [address.model_dump(exclude_none=True) for address in request.addresses]
    for contact in telecom:
        if contact.get("system") not in {"phone", "email"}:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid_telecom_system")
        if contact.get("use") not in {None, "home", "work", "mobile"}:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid_telecom_use")
        value = contact.get("value")
        if not isinstance(value, str) or not value.strip():
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid_telecom_value")
        if contact["system"] == "phone" and not PHONE_PATTERN.fullmatch(value):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid_phone_number")
        if contact["system"] == "email" and not EMAIL_PATTERN.fullmatch(value):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid_email")
        if set(contact) - {"system", "value", "use"}:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "unsupported_telecom_field")
    for address in addresses:
        if set(address) - {"line", "city", "postalCode", "country"}:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "unsupported_address_field")
        if "line" in address and (
            not isinstance(address["line"], list)
            or any(not isinstance(line, str) for line in address["line"])
        ):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid_address_line")
        if any(
            not isinstance(value, str)
            for key, value in address.items()
            if key != "line"
        ):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid_address_field")
    return {
        "resourceType": "Patient",
        "id": patient_id,
        "meta": {
            "profile": ["urn:lifeledger:fhir:StructureDefinition:core-patient|1.0.0"]
        },
        "active": True,
        "name": [
            {"use": "official", "text": request.current_name},
            *({"use": "old", "text": name} for name in request.previous_names),
        ],
        "birthDate": birth_date.isoformat(),
        "gender": request.gender,
        "telecom": telecom,
        "address": addresses,
        "extension": [{"url": "urn:lifeledger:synthetic-data", "valueBoolean": True}],
    }


def _validate_coverage(resource: dict[str, Any], coverage_id: str) -> str:
    if resource.get("resourceType") != "Coverage":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid_resource_type")
    if resource.get("status") not in {"active", "cancelled", "draft", "entered-in-error"}:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid_coverage_status")
    beneficiary = resource.get("beneficiary")
    reference = beneficiary.get("reference") if isinstance(beneficiary, dict) else None
    match = re.fullmatch(r"Patient/([A-Za-z0-9.-]+)", reference or "")
    if match is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid_beneficiary")
    payors = resource.get("payor")
    if not isinstance(payors, list) or not payors or any(
        not isinstance(payor, dict)
        or not isinstance(payor.get("display"), str)
        or not payor["display"].strip()
        or "reference" in payor
        for payor in payors
    ):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid_payor")
    identifiers = resource.get("identifier")
    if not isinstance(identifiers, list) or len(identifiers) != 1 or not any(
        isinstance(identifier, dict)
        and identifier.get("system") == "urn:lifeledger:coverage:insurance-number"
        and isinstance(identifier.get("value"), str)
        and identifier["value"].strip()
        for identifier in identifiers
    ):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid_insurance_identifier")
    extensions = resource.get("extension", [])
    if not isinstance(extensions, list) or any(
        not isinstance(extension, dict) for extension in extensions
    ):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid_coverage_extension")
    countries = [
        extension.get("valueString")
        for extension in extensions
        if isinstance(extension, dict)
        and extension.get("url") == "urn:lifeledger:fhir:StructureDefinition:coverage-country"
    ]
    if len(countries) != 1 or countries[0] not in ISO_COUNTRY_CODES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid_coverage_country")
    relationship = resource.get("relationship")
    if relationship is not None:
        codings = relationship.get("coding") if isinstance(relationship, dict) else None
        if (
            not isinstance(codings, list)
            or not codings
            or any(
                not isinstance(coding, dict)
                or coding.get("system")
                != "http://terminology.hl7.org/CodeSystem/subscriber-relationship"
                or coding.get("code") not in {"self", "spouse", "child", "parent", "other"}
                for coding in codings
            )
        ):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid_coverage_relationship"
            )
    resource["id"] = coverage_id
    meta = resource.setdefault("meta", {})
    if not isinstance(meta, dict):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "invalid_coverage_meta")
    profiles = meta.setdefault("profile", [])
    if not isinstance(profiles, list):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "invalid_coverage_profile")
    profile_url = "urn:lifeledger:fhir:StructureDefinition:core-coverage|1.0.0"
    if profile_url not in profiles:
        profiles.append(profile_url)
    resource["extension"] = [
        extension for extension in extensions
        if extension.get("url") != "urn:lifeledger:synthetic-data"
    ] + [
        {"url": "urn:lifeledger:synthetic-data", "valueBoolean": True}
    ]
    return match.group(1)
def _normalize_password(value: Any) -> Any:
    return unicodedata.normalize("NFC", value) if isinstance(value, str) else value


def _require_complexity(value: str) -> str:
    """Reject trivial secrets: need three of four character classes, no runs or sequences."""
    classes = (
        any(ch.islower() for ch in value),
        any(ch.isupper() for ch in value),
        any(ch.isdigit() for ch in value),
        any(not ch.isalnum() for ch in value),
    )
    folded = value.casefold()
    if sum(classes) < 3 or len(set(folded)) < 6:
        raise ValueError("password_too_weak")
    if any(
        folded[index:index + 6] in ("0123456789" * 2 + "abcdefghijklmnopqrstuvwxyz")
        for index in range(len(folded) - 5)
    ):
        raise ValueError("password_too_weak")
    return value


PASSWORD = Annotated[
    str, StringConstraints(min_length=14, max_length=256), BeforeValidator(_normalize_password)
]
BACKUP_PASSPHRASE = Annotated[str, StringConstraints(min_length=14, max_length=256)]
# Komplexität gilt nur beim Neuanlegen; Anmeldung/Restore akzeptieren weiterhin bestehende Geheimnisse.
NEW_PASSWORD = Annotated[PASSWORD, AfterValidator(_require_complexity)]
NEW_BACKUP_PASSPHRASE = Annotated[BACKUP_PASSPHRASE, AfterValidator(_require_complexity)]
NAME = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
BACKUP_AAD = b"LifeLedger backup envelope v2"
LOGGER = logging.getLogger(__name__)
MAX_DOCUMENT_BYTES = 10 * 1024 * 1024
MAX_BACKUP_DATABASE_BYTES = 64 * 1024 * 1024
BACKUP_PASSWORD_WRAPPER_KEY = "backup_additional_password_wrapper_v1"
BACKUP_IDENTITY_STATE_KEY = "backup_portable_identity_v1"
BACKUP_CREDENTIAL_KIND_KEY = "backup_credential_kind_v1"
IDENTITY_POLICY_KEY = "identity_mfa_policy_v1"
SESSION_LIFETIME = timedelta(minutes=30)
CAPABILITIES = {
    "Patient": {"read": "READ_PATIENT", "write": "WRITE_PATIENT"},
    "Coverage": {"read": "READ_COVERAGE", "write": "WRITE_COVERAGE"},
    "DocumentReference": {
        "read": "READ_DOCUMENT",
        "write": "WRITE_DOCUMENT",
    },
    "MedicationStatement": {
        "read": "READ_MEDICATION",
        "write": "WRITE_MEDICATION",
    },
    "Backup": {"create": "CREATE_BACKUP", "restore": "RESTORE_BACKUP"},
}
TABLES: dict[str, tuple[str, str]] = {
    "Patient": ("patients", "resource_id"),
    "Coverage": ("coverages", "resource_id"),
    "DocumentReference": ("document_references", "resource_id"),
    "MedicationStatement": ("medication_statements", "resource_id"),
}
RESOURCE_EVENTS = {
    "Patient": "fhir.created.v1",
    "Coverage": "fhir.created.v1",
    "DocumentReference": "fhir.created.v1",
    "MedicationStatement": "fhir.created.v1",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def default_database_path() -> Path:
    if os.name == "nt":
        local_app_data = os.environ.get("LOCALAPPDATA")
        base = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
        return base / "LifeLedger" / "lifeledger.sqlite3"
    return Path.home() / ".local" / "share" / "LifeLedger" / "lifeledger.sqlite3"


def _seal(key: bytes, table: str, resource_id: str, payload: Any) -> bytes:
    return encrypt_json(key, payload, f"{table}:{resource_id}".encode())


def _open(key: bytes, table: str, resource_id: str, payload: bytes) -> Any:
    return decrypt_json(key, payload, f"{table}:{resource_id}".encode())


def _seal_resource(
    key: bytes,
    table: str,
    resource_id: str,
    resource: dict[str, Any],
    provenance: dict[str, Any] | None = None,
) -> bytes:
    original_id = resource_id
    transformations: list[str] = []
    if resource["resourceType"] == "DocumentReference":
        attachment = resource["content"][0]["attachment"]
        original_id = attachment.get("hash") or resource_id
        transformations = (
            ["base64_decode", "mime_signature_check"]
            if attachment.get("data")
            else ["remote_url_preserved_without_download"]
        )
    envelope = {
        "resource": resource,
        "provenance": {
            "source": (provenance or {}).get("source", "MANUAL_ENTRY"),
            "connector_id": None,
            "original_id": (provenance or {}).get("original_id", original_id),
            "recorded_at": (provenance or {}).get("imported_at", utc_now()),
            "version": 1,
            "transformations": (provenance or {}).get("transformations", transformations),
            **({"import_id": provenance["import_id"]} if provenance and provenance.get("import_id") else {}),
            **({"previous": provenance["previous"]} if provenance and provenance.get("previous") else {}),
        },
    }
    return _seal(key, table, resource_id, envelope)


def _open_resource(
    key: bytes, table: str, resource_id: str, payload: bytes
) -> dict[str, Any]:
    return _open(key, table, resource_id, payload)["resource"]


class OwnerSetup(BaseModel):
    model_config = ConfigDict(extra="forbid")
    display_name: NAME
    password: NEW_PASSWORD
    mfa_policy: Literal["totp", "passkey", "passkey_totp_any", "passkey_totp"] = "totp"
    recovery_totp_secret: Annotated[str, StringConstraints(min_length=32, max_length=32)] | None = None
    passkey_recovery_key: Annotated[str, StringConstraints(min_length=1, max_length=16384)] | None = None


class TotpConfirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: PASSWORD
    code: Annotated[str, StringConstraints(pattern=r"^\d{6}$")]
    totp_label: NAME = "Primary authenticator"


class PasskeySetupChallengeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: PASSWORD
    recovery_key: Annotated[str, StringConstraints(min_length=1, max_length=16384)] | None = None


class PasskeySetupConfirmation(PasskeySetupChallengeRequest):
    challenge: Annotated[str, StringConstraints(min_length=32, max_length=512)]
    response: dict[str, Any]
    code: Annotated[str, StringConstraints(pattern=r"^\d{6}$")] | None = None
    totp_label: NAME = "Primary authenticator"
    passkey_label: NAME = "Primary passkey"


class PasskeyUnlockRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: PASSWORD
    challenge: Annotated[str, StringConstraints(min_length=32, max_length=512)]
    response: dict[str, Any]
    code: Annotated[str, StringConstraints(pattern=r"^\d{6}$")] | None = None
    passkey_credential_id: str | None = None
    totp_credential_id: str | None = None


class WindowsCredentialRegistration(BaseModel):
    model_config = ConfigDict(extra="forbid")
    credential_id: Annotated[str, StringConstraints(pattern=r"^[0-9a-fA-F-]{36}$")]
    public_key: Annotated[str, StringConstraints(min_length=32, max_length=2048)]
    signature: Annotated[str, StringConstraints(min_length=256, max_length=1024)]
    challenge: Annotated[str, StringConstraints(min_length=32, max_length=512)]
    code: Annotated[str, StringConstraints(pattern=r"^\d{6}$")] | None = None
    passkey_challenge: Annotated[str, StringConstraints(min_length=32, max_length=512)] | None = None
    passkey_response: dict[str, Any] | None = None
    passkey_credential_id: str | None = None
    totp_credential_id: str | None = None


class WindowsLoginChallengeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    credential_id: Annotated[str, StringConstraints(pattern=r"^[0-9a-fA-F-]{36}$")]
    public_key: Annotated[str, StringConstraints(min_length=32, max_length=2048)]


class WindowsLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    challenge: Annotated[str, StringConstraints(min_length=32, max_length=512)]
    signature: Annotated[str, StringConstraints(min_length=256, max_length=1024)]
    code: Annotated[str, StringConstraints(pattern=r"^\d{6}$")] | None = None
    passkey_challenge: Annotated[str, StringConstraints(min_length=32, max_length=512)] | None = None
    passkey_response: dict[str, Any] | None = None
    passkey_credential_id: str | None = None
    totp_credential_id: str | None = None


class AdditionalPasswordRegistration(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: NEW_PASSWORD
    password_proof: PASSWORD | None = None
    windows_challenge: Annotated[
        str, StringConstraints(min_length=32, max_length=512)
    ] | None = None
    windows_signature: Annotated[
        str, StringConstraints(min_length=256, max_length=1024)
    ] | None = None
    challenge: Annotated[
        str, StringConstraints(min_length=32, max_length=512)
    ] | None = None
    signature: Annotated[
        str, StringConstraints(min_length=256, max_length=1024)
    ] | None = None
    passkey_credential_id: str | None = None
    passkey_challenge: Annotated[
        str, StringConstraints(min_length=32, max_length=512)
    ] | None = None
    passkey_response: dict[str, Any] | None = None
    totp_credential_id: str | None = None
    code: Annotated[str, StringConstraints(pattern=r"^\d{6}$")] | None = None


class SetupResume(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: PASSWORD


class UnlockRequest(TotpConfirmation):
    totp_credential_id: str | None = None


class PatientContactPoint(BaseModel):
    model_config = ConfigDict(extra="forbid")
    system: Literal["phone", "email"]
    value: NAME
    use: Literal["home", "work", "mobile"] | None = None


class PatientAddress(BaseModel):
    model_config = ConfigDict(extra="forbid")
    line: list[str] | None = None
    city: str | None = None
    postalCode: str | None = None
    country: str | None = None


class PatientCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_name: NAME
    previous_names: list[NAME] = Field(default_factory=list)
    birth_date: Annotated[str, StringConstraints(pattern=r"^\d{4}-\d{2}-\d{2}$")]
    gender: Literal["male", "female", "other", "unknown"]
    telecom: list[PatientContactPoint] = Field(default_factory=list)
    addresses: list[PatientAddress] = Field(default_factory=list)
    synthetic: Literal[True]


class PatientReplace(PatientCreate):
    id: str | None = None
    active: bool | None = None


class FhirReference(BaseModel):
    reference: str | None = None
    display: str | None = None


class FhirExtension(BaseModel):
    model_config = ConfigDict(extra="allow")
    url: str
    valueBoolean: bool | None = None
    valueString: str | None = None


class FhirIdentifier(BaseModel):
    model_config = ConfigDict(extra="allow")
    system: str
    value: str


class FhirCoding(BaseModel):
    model_config = ConfigDict(extra="allow")
    system: str | None = None
    code: str | None = None
    display: str | None = None


class FhirCodeableConcept(BaseModel):
    model_config = ConfigDict(extra="allow")
    coding: list[FhirCoding] = Field(default_factory=list)
    text: str | None = None


class FhirCoverage(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)
    resourceType: Literal["Coverage"]
    id: str | None = None
    meta: dict[str, Any] | None = None
    status: Literal["active", "cancelled", "draft", "entered-in-error"]
    identifier: list[FhirIdentifier] = Field(default_factory=list)
    beneficiary: FhirReference
    payor: list[FhirReference] = Field(default_factory=list)
    relationship: FhirCodeableConcept | None = None
    type: FhirCodeableConcept | None = None
    class_: list[dict[str, Any]] | None = Field(default=None, alias="class")
    period: dict[str, Any] | None = None
    extension: list[FhirExtension] = Field(default_factory=list)


class CoverageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    resource: FhirCoverage
    synthetic: Literal[True]


class PatientDto(BaseModel):
    id: str
    active: bool
    current_name: str
    previous_names: list[str]
    birth_date: str
    gender: Literal["male", "female", "other", "unknown"]
    telecom: list[PatientContactPoint]
    addresses: list[PatientAddress]


class CoverageDates(BaseModel):
    id: str
    created_at: datetime
    cancelled_at: datetime | None


class FhirImportPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: Annotated[str, StringConstraints(min_length=2, max_length=28_000_000)]


class FhirImportDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    candidate_key: Annotated[str, StringConstraints(min_length=1, max_length=80)]
    action: Literal["new", "merge", "skip"]
    target_id: str | None = None
    fields: list[Annotated[str, StringConstraints(max_length=500)]] = Field(default_factory=list)


class FhirImportCommitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    preview_id: Annotated[str, StringConstraints(min_length=1, max_length=80)]
    decisions: list[FhirImportDecision]


class FhirImportFieldOption(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str
    current: Any
    imported: Any
    repeating: bool


class FhirImportMatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    label: str
    reason: Literal[
        "name_and_birth_date", "coverage_identifier", "resource_id",
        "identifier", "attachment_hash",
    ]
    field_options: list[FhirImportFieldOption]


class FhirImportCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str
    resource_type: Literal["Patient", "Coverage", "MedicationStatement", "DocumentReference"]
    original_id: str | None
    patient_reference: str | None
    warnings: list[str]
    display: str
    matches: list[FhirImportMatch]
    deduplicate: bool
    field_count: int


class FhirImportPreviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    preview_id: str
    source: Literal["LIFELEDGER_EXPORT", "EXTERNAL_FHIR_FILE"]
    resource_count: int
    supported_count: int
    unsupported_count: int
    field_count: int
    warning_count: int
    warnings: list[str]
    resources: list[FhirImportCandidate]


class FhirImportSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")
    import_id: str
    source: Literal["LIFELEDGER_EXPORT", "EXTERNAL_FHIR_FILE"]
    resource_count: int
    field_count: int
    unsupported_count: int
    warning_count: int
    warnings: list[str]


class DocumentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    patient_id: str
    title: NAME
    content_type: Literal["application/pdf", "text/plain", "image/png"]
    content_base64: Annotated[str, StringConstraints(min_length=4, max_length=139_810_136)]
    synthetic: Literal[True]


def document_title_for_content_type(title: str, content_type: str) -> str:
    extension = {
        "application/pdf": "pdf",
        "image/png": "png",
        "text/plain": "txt",
    }[content_type]
    normalized = title.strip()
    stem, separator, suffix = normalized.rpartition(".")
    if separator and suffix.lower() in {"pdf", "png", "txt"}:
        return f"{stem}.{extension}" if stem else extension
    return normalized


class MedicationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    patient_id: str
    medication_text: NAME
    status: Literal["active", "completed", "not-taken", "on-hold", "stopped", "unknown"] = "active"
    effective_datetime: datetime
    synthetic: Literal[True]


class BackupCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    passphrase: NEW_BACKUP_PASSPHRASE
    recovery_secret_confirmed: bool = False


class BackupSaved(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: Annotated[str, StringConstraints(min_length=1, max_length=4096)]


class BackupRestore(BaseModel):
    model_config = ConfigDict(extra="forbid")
    passphrase: BACKUP_PASSPHRASE
    backup_base64: Annotated[str, StringConstraints(min_length=64, max_length=128_000_000)]


class BackupReplace(BackupRestore):
    password: PASSWORD | None = None
    challenge: Annotated[str, StringConstraints(min_length=32, max_length=512)] | None = None
    signature: Annotated[str, StringConstraints(min_length=256, max_length=1024)] | None = None
    code: Annotated[str, StringConstraints(pattern=r"^\d{6}$")] | None = None
    passkey_challenge: Annotated[str, StringConstraints(min_length=32, max_length=512)] | None = None
    passkey_response: dict[str, Any] | None = None
    passkey_credential_id: str | None = None
    totp_credential_id: str | None = None


class BackupFileRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    passphrase: BACKUP_PASSPHRASE
    path: Annotated[str, StringConstraints(min_length=1, max_length=4096)]


class BackupFileCreate(BackupFileRequest):
    passphrase: NEW_BACKUP_PASSPHRASE
    recovery_secret_confirmed: bool = False


class BackupCatalogRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    passphrase: BACKUP_PASSPHRASE
    paths: list[Annotated[str, StringConstraints(min_length=1, max_length=4096)]] = Field(
        max_length=200
    )


class BackupFileReplace(BackupFileRequest):
    password: PASSWORD | None = None
    challenge: Annotated[str, StringConstraints(min_length=32, max_length=512)] | None = None
    signature: Annotated[str, StringConstraints(min_length=256, max_length=1024)] | None = None
    code: Annotated[str, StringConstraints(pattern=r"^\d{6}$")] | None = None
    passkey_challenge: Annotated[str, StringConstraints(min_length=32, max_length=512)] | None = None
    passkey_response: dict[str, Any] | None = None
    passkey_credential_id: str | None = None
    totp_credential_id: str | None = None


class SecurityReauthRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: PASSWORD | None = None
    windows_challenge: Annotated[str, StringConstraints(min_length=32, max_length=512)] | None = None
    windows_signature: Annotated[str, StringConstraints(min_length=256, max_length=1024)] | None = None
    passkey_credential_id: str | None = None
    passkey_challenge: Annotated[str, StringConstraints(min_length=32, max_length=512)] | None = None
    passkey_response: dict[str, Any] | None = None
    totp_credential_id: str | None = None
    code: Annotated[str, StringConstraints(pattern=r"^\d{6}$")] | None = None


class SessionTouchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    inactivity_minutes: Annotated[int, Field(ge=1, le=30)]


class BackupDelete(SecurityReauthRequest):
    path: Annotated[str, StringConstraints(min_length=1, max_length=4096)]


class BackupFileRegistration(BaseModel):
    path: Annotated[str, StringConstraints(min_length=1, max_length=4096)]
    passphrase: BACKUP_PASSPHRASE
    sha256: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class SecurityChallengeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    passkey_credential_id: str | None = None


class AddPasskeyRequest(SecurityReauthRequest):
    label: NAME
    challenge: Annotated[str, StringConstraints(min_length=32, max_length=512)]
    response: dict[str, Any]
    new_policy: Literal[
        "passkey", "passkey_totp_any", "passkey_totp"
    ] | None = None


class RestorePasskeyChallengeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    recovery_key: Annotated[str, StringConstraints(min_length=1, max_length=8192)]


class RestorePasskeyRequest(SecurityReauthRequest):
    recovery_key: Annotated[str, StringConstraints(min_length=1, max_length=8192)]
    challenge: Annotated[str, StringConstraints(min_length=32, max_length=512)]
    response: dict[str, Any]
    label: NAME | None = None
    new_policy: Literal[
        "passkey", "passkey_totp_any", "passkey_totp"
    ] | None = None


class RemoveCredentialRequest(SecurityReauthRequest):
    credential_id: str | None = None


class AddTotpRequest(SecurityReauthRequest):
    label: NAME
    credential_id: str
    secret: str
    confirmation_code: Annotated[str, StringConstraints(pattern=r"^\d{6}$")]
    restore_existing: bool = False
    new_policy: Literal["totp", "passkey_totp_any", "passkey_totp"] | None = None


class ChangePasswordRequest(SecurityReauthRequest):
    current_password: PASSWORD | None = None
    new_password: NEW_PASSWORD


class MfaPolicyUpgradeRequest(SecurityReauthRequest):
    new_policy: Literal["passkey_totp"]


class ResetSyntheticDatabase(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmation: Literal["DISCARD_SYNTHETIC_DATA"]


class ResetRevokedDevice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmation: Literal["ERASE_REVOKED_DEVICE"]


class ResetLocalDevice(SecurityReauthRequest):
    confirmation: Literal["RESET_LOCAL_CLIENT"]


def _write_wipe_marker(path: Path, marker: dict[str, Any]) -> None:
    temporary = Path(f"{path}.wipe")
    with temporary.open("w", encoding="utf-8") as target:
        os.chmod(temporary, 0o600)
        json.dump(marker, target, sort_keys=True, separators=(",", ":"))
        target.flush()
        os.fsync(target.fileno())
    os.replace(temporary, path)


def _complete_revoked_wipe(
    db_path: Path, identity_path: Path, blobs_dir: Path,
) -> None:
    known_files = (
        db_path,
        Path(f"{db_path}-wal"),
        Path(f"{db_path}-shm"),
        Path(f"{db_path}-journal"),
        bootstrap_path(db_path),
        identity_path,
        Path(f"{identity_path}.lock"),
        Path(f"{db_path}.causal-device"),
        Path(f"{db_path}.causal-device.lock"),
        Path(f"{db_path}.marmot.debug.jsonl"),
        Path(f"{db_path}.marmot.debug.jsonl.1"),
        Path(f"{db_path}.marmot.debug-enabled"),
        Path(f"{db_path}.setup"),
        bootstrap_path(Path(f"{db_path}.setup")),
        Path(f"{db_path}.recovery"),
        bootstrap_path(Path(f"{db_path}.recovery")),
        Path(f"{db_path}.replace"),
        bootstrap_path(Path(f"{db_path}.replace")),
        Path(f"{db_path}.replace-old"),
        Path(f"{db_path}.replace-in-progress"),
        Path(f"{db_path}.recovery-in-progress"),
        Path(f"{db_path}.recovery-wal"),
        Path(f"{db_path}.recovery-shm"),
        Path(f"{db_path}.recovery-journal"),
        Path(f"{db_path}.replace-wal"),
        Path(f"{db_path}.replace-shm"),
        Path(f"{db_path}.replace-journal"),
    )
    for candidate in known_files:
        candidate.unlink(missing_ok=True)
    for directory in (
        blobs_dir,
        Path(f"{blobs_dir}.transfer"),
        Path(f"{blobs_dir}.received"),
        Path(f"{db_path}.marmot"),
    ):
        if directory.is_symlink():
            directory.unlink()
        elif directory.exists():
            shutil.rmtree(directory)


BACKUP_TABLES = (
    "identity_owner", "patients", "document_references", "medication_statements",
    "coverages", "consent", "capability_grants", "audit", "event_outbox", "metadata",
)


def _backup_payload_aad(backup_id: str, key_version: int) -> bytes:
    return json.dumps(
        {
            "format": "lifledger-backup",
            "version": 2,
            "backup_id": backup_id,
            "key_version": key_version,
            "cipher": "AES-256-GCM",
        },
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")


def _backup_wrapper_aad(backup_id: str, key_version: int) -> bytes:
    return f"LifeLedger backup DEK wrapper v2:{backup_id}:{key_version}".encode()


def decrypt_backup(request: BackupRestore) -> tuple[bytes, bytes]:
    try:
        envelope = json.loads(b64decode(request.backup_base64))
        if not isinstance(envelope, dict) or set(envelope) != {
            "format",
            "version",
            "backup_id",
            "key_version",
            "kdf",
            "wrapped_dek",
            "cipher",
            "ciphertext",
        }:
            raise ValueError("invalid backup envelope")
        kdf = envelope.get("kdf")
        cipher = envelope.get("cipher")
        if not isinstance(kdf, dict) or not isinstance(cipher, dict):
            raise ValueError("invalid backup parameters")
        backup_id = envelope.get("backup_id")
        if (
            envelope.get("format") != "lifledger-backup"
            or type(envelope.get("version")) is not int
            or envelope["version"] != 2
            or type(envelope.get("key_version")) is not int
            or envelope["key_version"] != 1
            or not isinstance(backup_id, str)
            or str(uuid.UUID(backup_id)) != backup_id
        ):
            raise ValueError("unsupported backup")
        if (
            kdf.get("name") != "Argon2id"
            or kdf.get("time_cost") != ARGON2_TIME_COST
            or kdf.get("memory_kib") != ARGON2_MEMORY_KIB
            or kdf.get("parallelism") != ARGON2_PARALLELISM
            or cipher.get("name") != "AES-256-GCM"
        ):
            raise ValueError("unsupported backup parameters")
        salt = b64decode(kdf["salt"])
        wrapped_dek = b64decode(envelope["wrapped_dek"])
        nonce = b64decode(cipher["nonce"])
        ciphertext = b64decode(envelope["ciphertext"])
        if (
            len(salt) != 16
            or len(wrapped_dek) != 60
            or len(nonce) != 12
            or not ciphertext
            or len(ciphertext) > MAX_BACKUP_DATABASE_BYTES + 16
        ):
            raise ValueError("invalid backup parameters")
        data_key = decrypt_bytes(
            derive_key(request.passphrase, salt),
            wrapped_dek,
            _backup_wrapper_aad(backup_id, envelope["key_version"]),
        )
        if len(data_key) != 32:
            raise ValueError("invalid backup data key")
        encrypted_database = AESGCM(derive_backup_object_key(data_key)).decrypt(
            nonce,
            ciphertext,
            _backup_payload_aad(backup_id, envelope["key_version"]),
        )
    except (ValueError, KeyError, TypeError, json.JSONDecodeError, InvalidTag) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid_backup") from exc
    return encrypted_database, data_key


@contextmanager
def open_backup_database(
    request: BackupRestore,
) -> Iterator[tuple[sqlite.Connection, bytes]]:
    encrypted_database, data_key = decrypt_backup(request)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix="lifeledger-backup-", suffix=".sqlite3"
    )
    temporary_path = Path(temporary_name)
    source: sqlite.Connection | None = None
    try:
        with os.fdopen(descriptor, "wb") as target:
            target.write(encrypted_database)
            target.flush()
            os.fsync(target.fileno())
        source = connect_encrypted(temporary_path, data_key)
        verify_integrity(source)
        version = source.execute(
            "SELECT value FROM metadata WHERE key = 'schema_version'"
        ).fetchone()
        owners = source.execute("SELECT * FROM identity_owner").fetchall()
        if (
            version is None
            or version["value"] != SCHEMA_VERSION
            or len(owners) != 1
            or owners[0]["confirmed"] != 1
        ):
            raise ValueError("backup owner or version invalid")
        for row in source.execute("SELECT resource_id, payload FROM document_references"):
            document = _open_resource(data_key, "document_references", row["resource_id"], row["payload"])
            attachment = document["content"][0]["attachment"]
            if "data" in attachment or str(attachment.get("url", "")).startswith(LOCAL_BLOB_URL_PREFIX):
                raise ValueError("Legacy backup document format is unsupported.")
    except (
        OSError,
        sqlite.Error,
        LegacyDatabaseError,
        ValueError,
        KeyError,
        IndexError,
        TypeError,
        InvalidTag,
    ) as exc:
        if source is not None:
            source.close()
        temporary_path.unlink(missing_ok=True)
        Path(f"{temporary_path}-wal").unlink(missing_ok=True)
        Path(f"{temporary_path}-shm").unlink(missing_ok=True)
        Path(f"{temporary_path}-journal").unlink(missing_ok=True)
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid_backup") from exc
    try:
        yield source, data_key
    finally:
        if source is not None:
            source.close()
        temporary_path.unlink(missing_ok=True)
        Path(f"{temporary_path}-wal").unlink(missing_ok=True)
        Path(f"{temporary_path}-shm").unlink(missing_ok=True)
        Path(f"{temporary_path}-journal").unlink(missing_ok=True)


def check_backup_schema(
    source: sqlite.Connection, target: sqlite.Connection
) -> None:
    for table in BACKUP_TABLES:
        source_columns = source.execute(f'PRAGMA table_info("{table}")').fetchall()
        target_columns = target.execute(f'PRAGMA table_info("{table}")').fetchall()
        if not source_columns or [tuple(row)[1:] for row in source_columns] != [
            tuple(row)[1:] for row in target_columns
        ]:
            raise ValueError("backup schema mismatch")


def copy_backup_tables(
    source: sqlite.Connection,
    target: sqlite.Connection,
    *,
    include_owner: bool = True,
) -> None:
    for table in BACKUP_TABLES:
        if table == "identity_owner" and not include_owner:
            continue
        order = " ORDER BY rowid" if table == "audit" else ""
        if table == "metadata" and not include_owner:
            cursor = source.execute(
                'SELECT * FROM metadata WHERE key NOT IN (?, ?, ?)',
                (
                    BACKUP_PASSWORD_WRAPPER_KEY,
                    BACKUP_IDENTITY_STATE_KEY,
                    BACKUP_CREDENTIAL_KIND_KEY,
                ),
            )
        else:
            cursor = source.execute(f'SELECT * FROM "{table}"{order}')
        placeholders = ", ".join("?" for _ in cursor.description)
        while rows := cursor.fetchmany(128):
            target.executemany(f'INSERT INTO "{table}" VALUES ({placeholders})', rows)


def recover_interrupted_backup_replacement(database_path: Path) -> None:
    staged_database = Path(f"{database_path}.replace")
    staged_bootstrap = bootstrap_path(staged_database)
    previous_database = Path(f"{database_path}.replace-old")
    previous_bootstrap = bootstrap_path(previous_database)
    marker = Path(f"{database_path}.replace-in-progress")
    recovery_marker = Path(f"{database_path}.recovery-in-progress")
    recovery_identity = Path(f"{database_path}.recovery.identity")
    active_identity = Path(f"{database_path}.identity")

    if marker.exists():
        if marker.read_text(encoding="ascii") == "replace":
            for active, previous in (
                (database_path, previous_database),
                (bootstrap_path(database_path), previous_bootstrap),
            ):
                if previous.exists():
                    active.unlink(missing_ok=True)
                    os.replace(previous, active)
        else:
            raise RuntimeError("Unknown interrupted database replacement state.")
        marker.unlink(missing_ok=True)
    if recovery_marker.exists():
        recovery_state = recovery_marker.read_text(encoding="ascii")
        if recovery_state not in ("recover", "recover-identity"):
            raise RuntimeError("Unknown interrupted database recovery state.")
        database_path.unlink(missing_ok=True)
        bootstrap_path(database_path).unlink(missing_ok=True)
        if recovery_state == "recover-identity":
            active_identity.unlink(missing_ok=True)
        recovery_marker.unlink(missing_ok=True)

    for candidate in (
        staged_database,
        staged_bootstrap,
        Path(f"{staged_database}-wal"),
        Path(f"{staged_database}-shm"),
        Path(f"{staged_database}-journal"),
        recovery_identity,
    ):
        candidate.unlink(missing_ok=True)


class OwnerStatusResponse(BaseModel):
    owner_exists: bool
    owner_confirmed: bool
    reset_required: bool = False
    windows_registered: bool = False
    credential_kind: Literal["password", "recovery", "unknown"] = "unknown"
    additional_password_registered: bool = False
    passkey_registered: bool = False
    mfa_policy: Literal["totp", "passkey", "passkey_totp_any", "passkey_totp"] = "totp"
    passkeys: list[dict[str, str]] = Field(default_factory=list)
    totps: list[dict[str, str]] = Field(default_factory=list)
    removable_passkey_ids: list[str] = Field(default_factory=list)
    removable_totp_ids: list[str] = Field(default_factory=list)
    schema_version: str
    identity_version: str
    crypto_version: str
    backup_format_version: str


class SqlcipherDiagnosticResponse(BaseModel):
    engine_version: str
    database_encrypted: bool
    temp_storage_in_memory: bool
    correct_key_accepted: bool
    wrong_key_rejected: bool
    tampering_rejected: bool
    temporary_files_removed: bool


class OwnerSetupResponse(BaseModel):
    owner_id: str
    totp_secret: str
    totp_uri: str
    status: Literal["pending_mfa_confirmation"]


class WindowsOwnerSetup(BaseModel):
    model_config = ConfigDict(extra="forbid")
    display_name: NAME
    mfa_policy: Literal["totp", "passkey", "passkey_totp_any", "passkey_totp"] = "totp"
    recovery_totp_secret: Annotated[str, StringConstraints(min_length=32, max_length=32)] | None = None
    passkey_recovery_key: Annotated[str, StringConstraints(min_length=1, max_length=16384)] | None = None


class WindowsOwnerSetupResponse(OwnerSetupResponse):
    recovery_secret: str


class SessionResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"]
    expires_in: int
    security_warning: Literal["authentication_audit_unavailable"] | None = None


class FhirHumanName(BaseModel):
    text: str
    use: Literal["official", "old"] | None = None


class FhirNarrative(BaseModel):
    status: Literal["generated"]
    div: str


class PatientResource(BaseModel):
    resourceType: Literal["Patient"]
    id: str
    active: bool
    name: list[FhirHumanName]
    extension: list[FhirExtension]
    birthDate: date
    gender: Literal["male", "female", "other", "unknown"]
    telecom: list[PatientContactPoint] = Field(default_factory=list)
    address: list[PatientAddress] = Field(default_factory=list)
    text: FhirNarrative | None = None


class DocumentAttachment(BaseModel):
    model_config = ConfigDict(extra="allow")
    contentType: str | None = None
    title: str | None = None
    size: int | None = None
    hash: str | None = None
    data: str | None = None
    url: str | None = None


class DocumentContent(BaseModel):
    attachment: DocumentAttachment


class DocumentReferenceResource(BaseModel):
    resourceType: Literal["DocumentReference"]
    id: str
    status: Literal["current", "superseded", "entered-in-error"]
    subject: FhirReference
    date: datetime | None = None
    content: list[DocumentContent]
    extension: list[FhirExtension]


class MedicationConcept(BaseModel):
    text: str


class MedicationStatementResource(BaseModel):
    resourceType: Literal["MedicationStatement"]
    id: str
    status: Literal["active", "completed", "not-taken", "on-hold", "stopped", "unknown", "entered-in-error"]
    medicationCodeableConcept: MedicationConcept
    subject: FhirReference
    effectiveDateTime: datetime
    dateAsserted: datetime | None = None
    extension: list[FhirExtension]


class TimelineEntry(BaseModel):
    occurred_at: datetime
    resource_type: Literal["Patient", "DocumentReference", "MedicationStatement"]
    resource: PatientResource | DocumentReferenceResource | MedicationStatementResource


class BackupResponse(BaseModel):
    backup_base64: str
    sha256: str


class BackupHistoryEntry(BaseModel):
    saved_at: datetime
    path: str
    backup_id: str | None = None


class BackupFileVerification(BaseModel):
    path: str
    size_bytes: int
    sha256: str
    backup_id: str | None = None


class Session:
    def __init__(self, owner_id: str, key: bytes, method: Literal["password", "windows"]) -> None:
        self.owner_id = owner_id
        self.key = key
        self.method = method
        self.challenge_binding = secrets.token_bytes(32)
        self.expires_at = datetime.now(timezone.utc) + SESSION_LIFETIME
        self.active = True


class SessionStore:
    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}
        self._lock = threading.Lock()

    def issue(self, owner_id: str, key: bytes, method: Literal["password", "windows"] = "password") -> str:
        token = secrets.token_urlsafe(32)
        with self._lock:
            for session in self._sessions.values():
                session.active = False
            self._sessions.clear()
            self._sessions[token] = Session(owner_id, key, method)
        return token

    def resolve(self, token: str | None) -> Session:
        if not token:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "session_required")
        with self._lock:
            session = self._sessions.get(token)
            if session is None or session.expires_at <= datetime.now(timezone.utc):
                self._sessions.pop(token, None)
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "session_expired")
            return session

    def touch(self, session: Session, minutes: int) -> None:
        if type(minutes) is not int or not 1 <= minutes <= 30:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "invalid_inactivity_minutes",
            )
        with self._lock:
            if not session.active or session not in self._sessions.values():
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "session_expired")
            session.expires_at = datetime.now(timezone.utc) + timedelta(minutes=minutes)

    def promote_to_windows(self, session: Session) -> None:
        with self._lock:
            if not session.active or session not in self._sessions.values():
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "session_expired")
            session.method = "windows"

    def active_key(self) -> bytes | None:
        now = datetime.now(timezone.utc)
        with self._lock:
            for token, session in list(self._sessions.items()):
                if session.expires_at <= now or not session.active:
                    self._sessions.pop(token, None)
            session = next(iter(self._sessions.values()), None)
            return session.key if session is not None else None

    def clear(self) -> None:
        with self._lock:
            for session in self._sessions.values():
                session.active = False
            self._sessions.clear()


def _password_valid(stored_hash: str, password: str) -> bool:
    return verify_password(stored_hash, password)


def _owner_row(connection: sqlite.Connection) -> sqlite.Row | None:
    return connection.execute(
        "SELECT * FROM identity_owner LIMIT 1"
    ).fetchone()


def _unlock_key(
    owner: sqlite.Row, password: str, expected_key: bytes
) -> bytes | None:
    if not _password_valid(owner["password_hash"], password):
        return None
    wrap_key = derive_key(password, owner["kdf_salt"])
    try:
        stored_key = decrypt_bytes(
            wrap_key, owner["wrapped_key"], f"owner-key:{owner['owner_id']}".encode()
        )
    except (InvalidTag, ValueError):
        return None
    return expected_key if hmac.compare_digest(stored_key, expected_key) else None


def _audit(
    connection: sqlite.Connection,
    owner_id: str,
    key: bytes,
    event_type: str,
    details: dict[str, Any],
) -> None:
    event_id = str(uuid.uuid4())
    occurred_at = utc_now()
    payload = _seal(key, "audit", event_id, {
        "actor": owner_id,
        "action": event_type,
        "result": "success",
        **details,
    })
    connection.execute(
        "INSERT INTO audit(event_id, owner_id, event_type, occurred_at, payload) "
        "VALUES (?, ?, ?, ?, ?)",
        (event_id, owner_id, event_type, occurred_at, payload),
    )


def _authentication_audit(
    connection: sqlite.Connection, owner_id: str, key: bytes, event_type: str
) -> bool:
    connection.execute("SAVEPOINT authentication_audit")
    try:
        _audit(connection, owner_id, key, event_type, {})
    except sqlite.DatabaseError:
        connection.execute("ROLLBACK TO authentication_audit")
        connection.execute("RELEASE authentication_audit")
        return False
    connection.execute("RELEASE authentication_audit")
    return True


def _report_authentication_audit_failure(event_type: str) -> None:
    try:
        LOGGER.error("SECURITY_EVENT authentication_audit_unavailable event=%s", event_type)
    except OSError:
        # The response still exposes the failure when the fallback sink is unavailable.
        pass


def _outbox(
    connection: sqlite.Connection,
    owner_id: str,
    key: bytes,
    event_type: str,
    subject: str,
) -> None:
    event_id = str(uuid.uuid4())
    occurred_at = utc_now()
    payload = {
        "event_id": event_id,
        "event_type": event_type,
        "subject": subject,
    }
    connection.execute(
        "INSERT INTO event_outbox(event_id, owner_id, event_type, occurred_at, payload) "
        "VALUES (?, ?, ?, ?, ?)",
        (
            event_id,
            owner_id,
            event_type,
            occurred_at,
            _seal(key, "event_outbox", event_id, payload),
        ),
    )


class _AuthorizationDenied(HTTPException):
    def __init__(self, session: Session, resource_type: str, operation: str):
        super().__init__(status.HTTP_403_FORBIDDEN, "consent_or_capability_denied")
        self.owner_id = session.owner_id
        self.key = session.key
        self.resource_type = resource_type
        self.operation = operation


def _authorize(
    connection: sqlite.Connection,
    session: Session,
    resource_type: str,
    operation: str,
) -> None:
    _check_session(connection, session)
    required = CAPABILITIES.get(resource_type, {}).get(operation)
    if required is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "capability_denied")
    consent_rows = connection.execute(
        "SELECT consent_id, payload FROM consent WHERE owner_id = ? AND status = 'ACTIVE'",
        (session.owner_id,),
    ).fetchall()
    consent_allowed = False
    for row in consent_rows:
        payload = _open(session.key, "consent", row["consent_id"], row["payload"])
        if (
            resource_type in payload["resource_types"]
            and operation in payload["operations"]
        ):
            consent_allowed = True
            break
    grant_rows = connection.execute(
        "SELECT grant_id, payload FROM capability_grants "
        "WHERE owner_id = ? AND status = 'ACTIVE'",
        (session.owner_id,),
    ).fetchall()
    capability_allowed = any(
        required in _open(session.key, "capability_grants", row["grant_id"], row["payload"])["capabilities"]
        for row in grant_rows
    )
    if not consent_allowed or not capability_allowed:
        raise _AuthorizationDenied(session, resource_type, operation)


def _check_session(connection: sqlite.Connection, session: Session) -> None:
    owner = _owner_row(connection)
    if (
        not session.active
        or session.expires_at <= datetime.now(timezone.utc)
        or owner is None
        or owner["owner_id"] != session.owner_id
    ):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "session_expired")
    has_revocation_state = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' "
        "AND name IN ('causal_local_device', 'causal_authorization_tombstones') "
        "GROUP BY name"
    ).fetchall()
    if len(has_revocation_state) == 2:
        local = connection.execute(
            "SELECT device_id, device_epoch FROM causal_local_device WHERE owner_id = ?",
            (session.owner_id,),
        ).fetchone()
        if local:
            if connection.execute(
                "SELECT 1 FROM causal_authorization_tombstones "
                "WHERE owner_id = ? AND device_id = ? AND device_epoch = ? "
                "AND status = 'REVOKED'",
                (session.owner_id, local["device_id"], local["device_epoch"]),
            ).fetchone():
                raise HTTPException(
                    status.HTTP_403_FORBIDDEN, "device_authorization_revoked"
                )
            approval = connection.execute(
                "SELECT status FROM causal_device_approvals "
                "WHERE owner_id = ? AND device_id = ? AND device_epoch = ?",
                (session.owner_id, local["device_id"], local["device_epoch"]),
            ).fetchone()
            if approval is not None and approval["status"] != "approved":
                raise HTTPException(
                    status.HTTP_403_FORBIDDEN, "device_authorization_revoked"
                )


def _check_pairing_session(
    connection: sqlite.Connection, session: Session
) -> None:
    owner = _owner_row(connection)
    if (
        not session.active
        or session.expires_at <= datetime.now(timezone.utc)
        or owner is None
        or owner["owner_id"] != session.owner_id
    ):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "session_expired")


def _record_resource(
    connection: sqlite.Connection,
    session: Session,
    resource_type: str,
    resource_id: str,
    patient_id: str | None,
    resource: dict[str, Any],
    provenance: dict[str, Any] | None = None,
    created_at: str | None = None,
) -> str:
    table, _ = TABLES[resource_type]
    created_at = created_at or utc_now()
    payload = _seal_resource(session.key, table, resource_id, resource, provenance)
    if resource_type == "Patient":
        connection.execute(
            "INSERT INTO patients(resource_id, owner_id, created_at, payload) "
            "VALUES (?, ?, ?, ?)",
            (resource_id, session.owner_id, created_at, payload),
        )
    elif resource_type == "Coverage":
        if patient_id is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "patient_required")
        exists = connection.execute(
            "SELECT 1 FROM patients WHERE resource_id = ? AND owner_id = ?",
            (patient_id, session.owner_id),
        ).fetchone()
        if exists is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "patient_not_found")
        connection.execute(
            "INSERT INTO coverages(resource_id, owner_id, patient_id, created_at, payload) "
            "VALUES (?, ?, ?, ?, ?)",
            (resource_id, session.owner_id, patient_id, created_at, payload),
        )
    else:
        if patient_id is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "patient_required")
        exists = connection.execute(
            "SELECT 1 FROM patients WHERE resource_id = ? AND owner_id = ?",
            (patient_id, session.owner_id),
        ).fetchone()
        if exists is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "patient_not_found")
        target = (
            "document_references"
            if resource_type == "DocumentReference"
            else "medication_statements"
        )
        connection.execute(
            f"INSERT INTO {target}(resource_id, owner_id, patient_id, created_at, payload) "
            "VALUES (?, ?, ?, ?, ?)",
            (resource_id, session.owner_id, patient_id, created_at, payload),
        )
    _audit(connection, session.owner_id, session.key, "FHIR_CREATED", {
        "resource_type": resource_type,
        "resource_id": resource_id,
        **({"coverage_status": resource["status"]} if resource_type == "Coverage" else {}),
    })
    _outbox(
        connection,
        session.owner_id,
        session.key,
        RESOURCE_EVENTS[resource_type],
        resource_id,
    )
    return created_at

def _import_identity_matches(
    resource_type: str,
    current: dict[str, Any],
    incoming: dict[str, Any],
    original_id: str | None,
) -> bool:
    if resource_type == "Patient":
        def patient_name(resource: dict[str, Any]) -> str:
            return next(
                (name.get("text", "") for name in resource.get("name", [])
                 if isinstance(name, dict) and name.get("use") == "official"),
                "",
            )
        return (
            patient_name(current).casefold() == patient_name(incoming).casefold()
            and current.get("birthDate") == incoming.get("birthDate")
        )
    if resource_type == "Coverage":
        incoming_ids = {
            (item.get("system"), item.get("value"))
            for item in incoming.get("identifier", [])
            if isinstance(item, dict)
        }
        return bool(incoming_ids.intersection({
            (item.get("system"), item.get("value"))
            for item in current.get("identifier", [])
            if isinstance(item, dict)
        }))
    if resource_type == "MedicationStatement":
        if original_id and original_id == current.get("id"):
            return True
        incoming_ids = {
            (item.get("system"), item.get("value"))
            for item in incoming.get("identifier", [])
            if isinstance(item, dict)
        }
        return bool(incoming_ids.intersection({
            (item.get("system"), item.get("value"))
            for item in current.get("identifier", [])
            if isinstance(item, dict)
        }))
    if resource_type == "DocumentReference":
        if original_id and original_id == current.get("id"):
            return True
        incoming_content = incoming.get("content", [])
        current_content = current.get("content", [])
        incoming_attachment = (
            incoming_content[0].get("attachment", {})
            if incoming_content and isinstance(incoming_content[0], dict) else {}
        )
        current_attachment = (
            current_content[0].get("attachment", {})
            if current_content and isinstance(current_content[0], dict) else {}
        )
        incoming_hash = incoming_attachment.get("hash") if isinstance(incoming_attachment, dict) else None
        return bool(incoming_hash and incoming_hash == (
            current_attachment.get("hash") if isinstance(current_attachment, dict) else None
        ))
    return False


def _import_field_values(resource: dict[str, Any], prefix: str = "") -> list[tuple[str, Any]]:
    fields: list[tuple[str, Any]] = []
    for key, value in resource.items():
        if (
            key in {"resourceType", "meta"}
            or (not prefix and key == "id")
            or (key == "url" and prefix.startswith("extension["))
        ):
            continue
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            fields.extend(_import_field_values(value, path))
        elif isinstance(value, list):
            if prefix and not (key == "line" and prefix.startswith("address[")):
                continue
            for index, item in enumerate(value):
                if key == "extension" and isinstance(item, dict) and item.get("url") == "urn:lifeledger:synthetic-data":
                    continue
                item_path = f"{path}[{index}]"
                if isinstance(item, dict):
                    fields.extend(_import_field_values(item, item_path))
                else:
                    fields.append((item_path, item))
        else:
            fields.append((path, value))
    return fields


def _import_repeated_match(
    key: str,
    existing: list[Any],
    incoming: dict[str, Any],
    incoming_collection: list[Any],
) -> dict[str, Any] | None:
    candidates = [item for item in existing if isinstance(item, dict)]
    incoming_items = [item for item in incoming_collection if isinstance(item, dict)]

    def equal_identity(left: dict[str, Any], right: dict[str, Any]) -> bool:
        if key == "extension":
            return bool(left.get("url")) and left.get("url") == right.get("url")
        if key == "name":
            return bool(left.get("use")) and left.get("use") == right.get("use")
        if key == "identifier":
            return bool(left.get("system")) and left.get("system") == right.get("system")
        if key == "telecom":
            return (
                left.get("system") == right.get("system")
                and left.get("use") == right.get("use")
            )
        if key == "address":
            if left.get("use") and left.get("use") == right.get("use"):
                return True
            return (
                left.get("country") == right.get("country")
                and left.get("postalCode") == right.get("postalCode")
            )
        if key == "content":
            left_attachment = left.get("attachment", {})
            right_attachment = right.get("attachment", {})
            left_hash = left_attachment.get("hash") if isinstance(left_attachment, dict) else None
            right_hash = right_attachment.get("hash") if isinstance(right_attachment, dict) else None
            return bool(left_hash) and left_hash == right_hash
        if key == "class":
            return bool(left.get("name")) and left.get("name") == right.get("name")
        return False

    matching_existing = [item for item in candidates if equal_identity(item, incoming)]
    matching_incoming = [item for item in incoming_items if equal_identity(item, incoming)]
    if len(matching_existing) == len(matching_incoming) == 1:
        return matching_existing[0]
    if key in {"address", "content"} and not matching_existing and len(candidates) == len(incoming_items) == 1:
        return candidates[0]
    return None


def _get_path_value(resource: dict[str, Any], path: str) -> Any:
    current: Any = resource
    for token in path.split("."):
        match = re.fullmatch(r"([A-Za-z][A-Za-z0-9]*)(?:\[(\d+)\])?", token)
        if match is None or not isinstance(current, dict):
            return None
        key, index = match.groups()
        current = current.get(key)
        if index is not None:
            if not isinstance(current, list) or int(index) >= len(current):
                return None
            current = current[int(index)]
    return current


def _set_path_value(resource: dict[str, Any], path: str, value: Any) -> None:
    current: dict[str, Any] | list[Any] = resource
    tokens = path.split(".")
    for position, token in enumerate(tokens):
        match = re.fullmatch(r"([A-Za-z][A-Za-z0-9]*)(?:\[(\d+)\])?", token)
        if match is None or not isinstance(current, dict):
            raise HTTPException(status.HTTP_409_CONFLICT, "import_field_type_conflict")
        key, index = match.groups()
        last = position == len(tokens) - 1
        if index is None:
            if last:
                current[key] = value
                return
            child = current.setdefault(key, {})
            if not isinstance(child, (dict, list)):
                raise HTTPException(status.HTTP_409_CONFLICT, "import_field_type_conflict")
            current = child
            continue
        collection = current.setdefault(key, [])
        if not isinstance(collection, list):
            raise HTTPException(status.HTTP_409_CONFLICT, "import_field_type_conflict")
        item_index = int(index)
        while len(collection) <= item_index:
            collection.append(None)
        if last:
            collection[item_index] = value
            return
        child = collection[item_index]
        if child is None:
            child = {}
            collection[item_index] = child
        if not isinstance(child, (dict, list)):
            raise HTTPException(status.HTTP_409_CONFLICT, "import_field_type_conflict")
        current = child


def _import_existing_value(
    existing: dict[str, Any], incoming: dict[str, Any], path: str
) -> Any:
    repeated = re.fullmatch(r"([A-Za-z][A-Za-z0-9]*)\[(\d+)\]\.(.+)", path)
    if repeated:
        key, index, field_path = repeated.groups()
        existing_collection = existing.get(key, [])
        incoming_collection = incoming.get(key, [])
        if not isinstance(existing_collection, list) or not isinstance(incoming_collection, list):
            return None
        incoming_index = int(index)
        if incoming_index >= len(incoming_collection) or not isinstance(incoming_collection[incoming_index], dict):
            return None
        incoming_item = incoming_collection[incoming_index]
        candidate = _import_repeated_match(
            key, existing_collection, incoming_item, incoming_collection
        )
        return _get_path_value(candidate, field_path) if candidate is not None else None
    return _get_path_value(existing, path)


def _import_field_options(
    existing: dict[str, Any], incoming: dict[str, Any]
) -> list[dict[str, Any]]:
    options = []
    for path, value in _import_field_values(incoming):
        current = _import_existing_value(existing, incoming, path)
        if current != value:
            options.append({
                "path": path,
                "current": current,
                "imported": value,
                "repeating": "[" in path,
            })
    return options


def _merge_import_fields(
    existing: dict[str, Any], incoming: dict[str, Any], selected: set[str]
) -> dict[str, Any]:
    merged = json.loads(json.dumps(existing))
    repeated_fields: dict[tuple[str, int], list[tuple[str, Any]]] = {}
    for path, value in _import_field_values(incoming):
        if path not in selected:
            continue
        repeated = re.fullmatch(r"([A-Za-z][A-Za-z0-9]*)\[(\d+)\]\.(.+)", path)
        if repeated:
            key, index, field_path = repeated.groups()
            collection = incoming.get(key, [])
            source_item = collection[int(index)] if int(index) < len(collection) else None
            if not isinstance(source_item, dict):
                raise HTTPException(status.HTTP_409_CONFLICT, "import_field_type_conflict")
            marker = (key, int(index))
            repeated_fields.setdefault(marker, []).append((field_path, value))
            continue
        _set_path_value(merged, path, value)
    for (key, index), fields in repeated_fields.items():
        collection = merged.setdefault(key, [])
        source_item = incoming[key][index]
        if not isinstance(collection, list) or not isinstance(source_item, dict):
            raise HTTPException(status.HTTP_409_CONFLICT, "import_field_type_conflict")
        existing_item = _import_repeated_match(
            key, collection, source_item, incoming.get(key, [])
        )
        if existing_item is not None:
            for path, value in fields:
                _set_path_value(existing_item, path, value)
        else:
            item: dict[str, Any] = {}
            for path, value in fields:
                _set_path_value(item, path, value)
            for identity_field in ("use", "system", "name", "url"):
                if identity_field in source_item:
                    item.setdefault(identity_field, source_item[identity_field])
            if key == "telecom" and "use" in source_item:
                item.setdefault("use", source_item["use"])
            if item not in collection:
                collection.append(item)
    return merged


def create_app(
    database_path: str | Path | None = None,
    *,
    ipc_secret: bytes | None = None,
    dev_api: bool = False,
) -> FastAPI:
    configured_path = database_path or os.environ.get(
        "LIFELEDGER_DATABASE",
        str(default_database_path()),
    )
    db_path = Path(configured_path)
    blobs_dir = Path(f"{db_path}.blobs")
    identity_path = Path(f"{db_path}.identity")
    revocation_marker_path = nostr_sync.revocation_marker_path(db_path)
    try:
        revocation_marker = json.loads(
            revocation_marker_path.read_text(encoding="utf-8")
        )
        if (
            revocation_marker.get("wipe_authorized") is True
            and revocation_marker.get("wipe_complete") is not True
        ):
            _complete_revoked_wipe(db_path, identity_path, blobs_dir)
            revocation_marker["wipe_complete"] = True
            _write_wipe_marker(revocation_marker_path, revocation_marker)
    except FileNotFoundError:
        pass
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError("revocation marker unavailable or invalid") from exc
    database_state_lock = DatabaseStateLock(db_path)
    database_initialized = False
    sessions = SessionStore()
    hello_challenges = HelloChallenges()
    passkey_ceremonies = PasskeyCeremonies(
        rp_id="localhost", origin="https://localhost"
    )
    import_previews: dict[str, dict[str, Any]] = {}
    import_previews_lock = threading.Lock()
    app = FastAPI(
        title="LifeLedger Offline Slice API",
        version="1.0.0",
        description=(
            "Local-only API for synthetic Patient, Coverage, DocumentReference "
            "and MedicationStatement data."
        ),
    )
    app.state.database_path = db_path
    app.state.bootstrap_path = bootstrap_path(db_path)
    app.state.sessions = sessions
    app.state.identity_path = identity_path
    app.state.ipc_secret = ipc_secret
    app.state.dev_api = (
        ipc_secret is None
        and (
            dev_api
            or os.environ.get("LIFELEDGER_DEV_MODE") == "1"
        )
    )

    P = ParamSpec("P")
    R = TypeVar("R")

    def serialized_database_state(function: Callable[P, R]) -> Callable[P, R]:
        @wraps(function)
        def guarded(*args: P.args, **kwargs: P.kwargs) -> R:
            with database_state_lock:
                return function(*args, **kwargs)

        return guarded

    def store_document_blob(resource: dict[str, Any], key: bytes) -> dict[str, Any]:
        resource = json.loads(json.dumps(resource))
        attachment = resource["content"][0]["attachment"]
        if "data" in attachment:
            content = b64decode(attachment.pop("data"))
            identifier, digest = write_blob(blobs_dir, key, io.BytesIO(content), len(content))
            if not hmac.compare_digest(bytes.fromhex(digest), hashlib.sha256(content).digest()):
                raise RuntimeError("Document blob digest mismatch.")
            attachment["url"] = LOCAL_BLOB_URL_PREFIX + identifier
        return resource

    def load_document_blob(resource: dict[str, Any], key: bytes) -> dict[str, Any]:
        resource = json.loads(json.dumps(resource))
        attachment = resource["content"][0]["attachment"]
        url = attachment.get("url")
        if isinstance(url, str) and url.startswith(LOCAL_BLOB_URL_PREFIX):
            try:
                content = read_blob(blobs_dir, key, url.removeprefix(LOCAL_BLOB_URL_PREFIX))
                if len(content) != attachment["size"] or not hmac.compare_digest(
                    hashlib.sha256(content).digest(), b64decode(attachment["hash"])
                ):
                    raise BlobIntegrityError("Document metadata mismatch.")
            except (ValueError, KeyError) as exc:
                raise HTTPException(status.HTTP_409_CONFLICT, "document_integrity_failure") from exc
            attachment.pop("url")
            attachment["data"] = b64encode(content)
        return resource

    def referenced_blobs(db: sqlite.Connection, key: bytes) -> dict[str, Path]:
        blobs: dict[str, Path] = {}
        for row in db.execute("SELECT resource_id, payload FROM document_references"):
            resource = _open_resource(key, "document_references", row["resource_id"], row["payload"])
            attachment = resource["content"][0]["attachment"]
            if "data" in attachment:
                raise BackupIntegrityError("Legacy inline document requires explicit reset.")
            url = attachment.get("url")
            if isinstance(url, str) and url.startswith(LOCAL_BLOB_URL_PREFIX):
                identifier = url.removeprefix(LOCAL_BLOB_URL_PREFIX)
                if identifier in blobs:
                    raise BackupIntegrityError("Duplicate document blob reference.")
                blobs[identifier] = blob_path(blobs_dir, identifier)
        verify_backup_blob_set(db, key, blobs)
        return blobs

    def require_backup_recovery_confirmation(confirmed: bool) -> None:
        if (
            read_bootstrap_credential_kind(db_path) == "recovery"
            and read_additional_password_wrapper(db_path) is None
            and not confirmed
        ):
            raise HTTPException(
                status.HTTP_409_CONFLICT, "recovery_secret_confirmation_required"
            )

    def install_verified_blobs(blobs: dict[str, Path]) -> None:
        blobs_dir.mkdir(parents=True, exist_ok=True)
        for identifier, source in blobs.items():
            destination = blob_path(blobs_dir, identifier)
            if destination.exists():
                with source.open("rb") as left, destination.open("rb") as right:
                    while True:
                        chunk = left.read(1024 * 1024)
                        if chunk != right.read(1024 * 1024):
                            raise BackupIntegrityError("Existing document blob conflicts with backup.")
                        if not chunk:
                            break
                continue
            descriptor, temporary_name = tempfile.mkstemp(prefix=".restore-", dir=blobs_dir)
            temporary = Path(temporary_name)
            try:
                with os.fdopen(descriptor, "wb") as writer, source.open("rb") as reader:
                    shutil.copyfileobj(reader, writer, length=1024 * 1024)
                    writer.flush()
                    os.fsync(writer.fileno())
                os.replace(temporary, destination)
            finally:
                temporary.unlink(missing_ok=True)

    @contextmanager
    def connection(path: str | Path = db_path, key: bytes | None = None):
        selected_key = key or sessions.active_key()
        if selected_key is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "database_locked")
        with database_state_lock, encrypted_connection(path, selected_key) as opened:
            yield opened

    @contextmanager
    def transaction(path: str | Path = db_path, key: bytes | None = None):
        selected_key = key or sessions.active_key()
        if selected_key is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "database_locked")
        with database_state_lock:
            try:
                with encrypted_transaction(path, selected_key) as opened:
                    yield opened
            except _AuthorizationDenied as exc:
                with encrypted_transaction(path, selected_key) as audit_db:
                    _audit(audit_db, exc.owner_id, exc.key, "ACCESS_DENIED", {
                        "result": "denied",
                        "resource_type": exc.resource_type,
                        "operation": exc.operation,
                    })
                raise

    def unlock_owner_credential(owner: sqlite.Row, password: str, data_key: bytes) -> bytes | None:
        if _unlock_key(owner, password, data_key) is not None:
            return data_key
        wrapper = read_additional_password_wrapper(db_path)
        if wrapper is None:
            return None
        try:
            candidate = decrypt_bytes(
                derive_key(password, b64decode(wrapper["salt"])),
                b64decode(wrapper["wrapped_dek"]),
                f"owner-key:{owner['owner_id']}".encode(),
            )
        except (InvalidTag, ValueError):
            return None
        return data_key if hmac.compare_digest(candidate, data_key) else None

    def snapshot_password_wrapper(snapshot: sqlite.Connection) -> None:
        snapshot.execute(
            "INSERT OR REPLACE INTO metadata(key, value) VALUES (?, ?)",
            (BACKUP_CREDENTIAL_KIND_KEY, read_bootstrap_credential_kind(db_path)),
        )
        wrapper = read_additional_password_wrapper(db_path)
        if wrapper is not None:
            snapshot.execute(
                "INSERT OR REPLACE INTO metadata(key, value) VALUES (?, ?)",
                (BACKUP_PASSWORD_WRAPPER_KEY, json.dumps(wrapper, sort_keys=True)),
            )

    def snapshot_identity(snapshot: sqlite.Connection, owner_id: str, data_key: bytes) -> None:
        policy = snapshot.execute(
            "SELECT value FROM metadata WHERE key = ?", (IDENTITY_POLICY_KEY,)
        ).fetchone()
        if policy is not None and not identity_path.exists():
            raise ValueError("Passkey identity state is missing.")
        if identity_path.exists():
            identity = IdentityStore(identity_path, owner_id)
            owner = _owner_row(snapshot)
            if owner is None or owner["owner_id"] != owner_id:
                raise ValueError("Backup identity has no matching owner.")
            portable = identity.export_backup_state()
            if policy is not None and (
                portable["mfa_policy"] == "totp"
                or policy["value"] != portable["mfa_policy"]
            ):
                raise ValueError("Passkey identity policy does not match the database.")
            if portable["mfa_policy"] != "totp":
                snapshot.execute(
                    "INSERT OR REPLACE INTO metadata(key, value) VALUES (?, ?)",
                    (IDENTITY_POLICY_KEY, portable["mfa_policy"]),
                )
            snapshot.execute(
                "INSERT OR REPLACE INTO metadata(key, value) VALUES (?, ?)",
                (BACKUP_IDENTITY_STATE_KEY, b64encode(identity.seal_backup_state(data_key))),
            )

    def database_mfa_policy(snapshot: sqlite.Connection) -> Literal[
        "totp", "passkey", "passkey_totp_any", "passkey_totp"
    ]:
        row = snapshot.execute(
            "SELECT value FROM metadata WHERE key = ?", (IDENTITY_POLICY_KEY,)
        ).fetchone()
        if row is None:
            return "totp"
        policy = row["value"]
        if policy not in ("passkey", "passkey_totp_any", "passkey_totp"):
            raise ValueError("Invalid backup MFA policy.")
        return policy

    def stage_recovered_identity(snapshot: sqlite.Connection, data_key: bytes) -> Path | None:
        row = snapshot.execute(
            "SELECT value FROM metadata WHERE key = ?", (BACKUP_IDENTITY_STATE_KEY,)
        ).fetchone()
        if row is None:
            return None
        owner = _owner_row(snapshot)
        if owner is None:
            raise ValueError("Backup identity has no owner.")
        stage = Path(f"{db_path}.recovery.identity")
        if stage.exists() or identity_path.exists():
            raise ValueError("Identity state already exists.")
        identity = IdentityStore(stage, owner["owner_id"])
        try:
            record = identity.open_backup_state(data_key, b64decode(row["value"]))
        except (InvalidTag, TypeError, ValueError, IdentityStoreError) as exc:
            raise ValueError("Invalid backup identity state.") from exc
        if record["mfa_policy"] != "totp":
            snapshot.execute(
                "INSERT OR REPLACE INTO metadata(key, value) VALUES (?, ?)",
                (IDENTITY_POLICY_KEY, record["mfa_policy"]),
            )
        identity.restore_backup_state(record, allow_windows=True)
        if "windows" in record and not identity.has_windows_binding():
            identity.remove_windows_binding()
        snapshot.execute("DELETE FROM metadata WHERE key = ?", (BACKUP_IDENTITY_STATE_KEY,))
        return stage

    def check_replacement_identity(
        snapshot: sqlite.Connection, data_key: bytes, session: Session,
    ) -> dict | None:
        row = snapshot.execute(
            "SELECT value FROM metadata WHERE key = ?", (BACKUP_IDENTITY_STATE_KEY,)
        ).fetchone()
        if row is None:
            if identity_path.exists():
                current = IdentityStore(identity_path, session.owner_id).export_backup_state()
                if current["mfa_policy"] != "totp":
                    raise ValueError("Backup is missing passkey identity state.")
            return None
        owner = _owner_row(snapshot)
        if owner is None or owner["owner_id"] != session.owner_id or not identity_path.exists():
            raise ValueError("Backup identity does not match the current identity.")
        if not hmac.compare_digest(data_key, session.key):
            raise ValueError("Backup data key does not match the current identity.")
        identity = IdentityStore(identity_path, session.owner_id)
        try:
            saved = identity.open_backup_state(data_key, b64decode(row["value"]))
        except (InvalidTag, TypeError, ValueError, IdentityStoreError) as exc:
            raise ValueError("Invalid backup identity state.") from exc
        current = identity.export_backup_state(include_windows=True)
        comparable_saved = json.loads(json.dumps(saved))
        if comparable_saved["mfa_policy"] != current["mfa_policy"]:
            raise ValueError("Backup identity policy does not match.")
        current_totps = {item["id"]: item for item in current["totps"]}
        for item in comparable_saved["totps"]:
            existing = current_totps.get(item["id"])
            if existing is not None and item["secret"] != existing["secret"]:
                raise ValueError("Backup TOTP does not match the current identity.")
        current_passkeys = {item["id"]: item for item in current["passkeys"]}
        for item in comparable_saved["passkeys"]:
            existing = current_passkeys.get(item["id"])
            if existing is not None and (
                item["credential_data"] != existing["credential_data"]
                or item["backup_eligible"] != existing["backup_eligible"]
            ):
                raise ValueError("Backup passkey does not match the current identity.")
        if "windows" not in comparable_saved:
            pass
        elif current.get("windows") != comparable_saved["windows"]:
            raise ValueError("Backup Windows binding does not match the current identity.")
        return saved

    def merge_replacement_identity(session: Session, saved: dict | None) -> None:
        if saved is not None:
            IdentityStore(identity_path, session.owner_id).restore_backup_state(
                saved,
                merge_existing=True,
                retain_windows=True,
                allow_windows=True,
            )

    def extract_snapshot_password_wrapper(snapshot: sqlite.Connection) -> dict[str, str] | None:
        row = snapshot.execute(
            "SELECT value FROM metadata WHERE key = ?", (BACKUP_PASSWORD_WRAPPER_KEY,)
        ).fetchone()
        if row is None:
            return None
        try:
            wrapper = json.loads(row["value"])
            if (
                not isinstance(wrapper, dict)
                or set(wrapper) != {"salt", "wrapped_dek"}
                or len(b64decode(wrapper["salt"])) != 16
                or len(b64decode(wrapper["wrapped_dek"])) != 60
            ):
                raise ValueError("Invalid backup password wrapper.")
        except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
            raise ValueError("Invalid backup password wrapper.") from exc
        snapshot.execute("DELETE FROM metadata WHERE key = ?", (BACKUP_PASSWORD_WRAPPER_KEY,))
        return wrapper

    def extract_snapshot_credential_kind(
        snapshot: sqlite.Connection,
    ) -> Literal["password", "recovery", "unknown"]:
        row = snapshot.execute(
            "SELECT value FROM metadata WHERE key = ?", (BACKUP_CREDENTIAL_KIND_KEY,)
        ).fetchone()
        snapshot.execute("DELETE FROM metadata WHERE key = ?", (BACKUP_CREDENTIAL_KIND_KEY,))
        if row is None:
            return "unknown"
        kind = row["value"]
        if kind not in ("password", "recovery", "unknown"):
            raise ValueError("Invalid backup credential kind.")
        return kind

    def verify_replacement_totp(
        owner: sqlite.Row, data_key: bytes, code: str,
        credential_id: str | None = None,
    ) -> int:
        if identity_path.exists():
            try:
                identity = IdentityStore(identity_path, owner["owner_id"])
                step = identity.consume_totp_step(
                    code, credential_id=credential_id
                )
                if step is None:
                    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_mfa_code")
            except HTTPException:
                raise
            except (OSError, RuntimeError, ValueError) as exc:
                raise HTTPException(
                    status.HTTP_503_SERVICE_UNAVAILABLE, "windows_identity_store_unavailable"
                ) from exc
            return step
        secret = decrypt_bytes(
            data_key, owner["totp_ciphertext"], f"owner-totp:{owner['owner_id']}".encode()
        ).decode()
        step = _totp_step(secret, code, owner["last_totp_step"])
        if step is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_mfa_code")
        return step

    def verify_restore_authentication(
        owner: sqlite.Row, session: Session, request: BackupReplace | BackupFileReplace,
        connection: sqlite.Connection,
    ) -> int:
        if session.method == "password":
            if request.password is None:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "password_required")
            if unlock_owner_credential(owner, request.password, session.key) is None:
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_credentials")
        else:
            if request.challenge is None or request.signature is None:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "windows_hello_proof_required")
            try:
                binding = IdentityStore(identity_path, session.owner_id).windows_binding()
                challenge = b64decode(request.challenge)
                signature = b64decode(request.signature)
            except (OSError, RuntimeError, ValueError, TypeError) as exc:
                raise HTTPException(
                    status.HTTP_503_SERVICE_UNAVAILABLE, "windows_identity_store_unavailable"
                ) from exc
            if not hello_challenges.verify(
                challenge, signature, session.owner_id, binding["credential_id"], "restore",
                binding["public_key"], binding=session.challenge_binding,
            ):
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "windows_authentication_failed")
        policy_row = connection.execute(
            "SELECT value FROM metadata WHERE key = ?", (IDENTITY_POLICY_KEY,)
        ).fetchone()
        if policy_row is not None:
            if (
                policy_row["value"] == "passkey_totp_any"
                and (
                    request.passkey_challenge is None
                    or request.passkey_response is None
                )
            ):
                try:
                    identity = IdentityStore(identity_path, session.owner_id)
                    if request.code is None or not identity.verify_totp_for_any_policy(
                        request.code,
                        credential_id=request.totp_credential_id,
                    ):
                        raise HTTPException(
                            status.HTTP_401_UNAUTHORIZED, "invalid_mfa_code"
                        )
                except HTTPException:
                    raise
                except (OSError, RuntimeError, ValueError) as exc:
                    raise HTTPException(
                        status.HTTP_503_SERVICE_UNAVAILABLE,
                        "windows_identity_store_unavailable",
                    ) from exc
                return 0
            if request.passkey_challenge is None or request.passkey_response is None:
                raise HTTPException(
                    status.HTTP_400_BAD_REQUEST, "passkey_proof_required"
                )
            try:
                identity = IdentityStore(identity_path, session.owner_id)
                if not identity.verify_passkey_factors(
                    request.passkey_response,
                    challenge=b64decode(request.passkey_challenge),
                    ceremonies=passkey_ceremonies,
                    purpose="reauthenticate",
                    code=request.code,
                    credential_id=request.passkey_credential_id,
                    totp_credential_id=request.totp_credential_id,
                ):
                    raise HTTPException(
                        status.HTTP_401_UNAUTHORIZED, "passkey_authentication_failed"
                    )
            except HTTPException:
                raise
            except (OSError, RuntimeError, TypeError, ValueError) as exc:
                raise HTTPException(
                    status.HTTP_401_UNAUTHORIZED, "passkey_authentication_failed"
                ) from exc
            if policy_row["value"] == "passkey_totp":
                return owner["last_totp_step"] or 0
            return owner["last_totp_step"] or 0
        if request.code is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "totp_required")
        return verify_replacement_totp(
            owner, session.key, request.code, request.totp_credential_id
        )

    @app.exception_handler(HTTPException)
    async def api_http_error(request: Request, exc: HTTPException) -> JSONResponse:
        code = str(exc.detail) if isinstance(exc.detail, str) else "request_failed"
        response_status = (
            status.HTTP_400_BAD_REQUEST
            if exc.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
            else exc.status_code
        )
        return JSONResponse(
            status_code=response_status,
            content={
                "detail": code,
                "message_key": code,
                "correlation_id": uuid.uuid4().hex,
            },
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def api_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        details = [
            {
                "field": ".".join(str(item) for item in error["loc"][1:]),
                "reason": error["type"],
            }
            for error in exc.errors()
        ] if request.url.path.startswith("/api/v1/nostr/pairing/") else None
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "detail": "validation_error",
                "message_key": "validation_error",
                "correlation_id": uuid.uuid4().hex,
                **({"validation_errors": details} if details else {}),
            },
        )

    @app.exception_handler(Exception)
    async def api_internal_error(request: Request, exc: Exception) -> JSONResponse:
        correlation_id = uuid.uuid4().hex
        LOGGER.exception(
            "Unhandled API error (correlation_id=%s, path=%s)",
            correlation_id, request.url.path,
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "detail": "internal_server_error",
                "message_key": "internal_server_error",
                "correlation_id": correlation_id,
            },
        )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "tauri://localhost",
            "http://tauri.localhost",
            "http://localhost:1420",
        ],
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

    def initialize_database_state() -> None:
        nonlocal database_initialized
        def recovery_pending() -> bool:
            return (
                Path(f"{db_path}.replace-in-progress").exists()
                or Path(f"{db_path}.recovery-in-progress").exists()
            )

        if not database_initialized or recovery_pending():
            with database_state_lock:
                if not database_initialized or recovery_pending():
                    recover_interrupted_backup_replacement(db_path)
                    database_initialized = True

    @app.middleware("http")
    async def require_tauri_ipc(request: Request, call_next):
        if app.state.ipc_secret is not None:
            supplied = request.headers.get("X-LifeLedger-IPC", "").encode()
            expected = app.state.ipc_secret.hex().encode()
            if not hmac.compare_digest(supplied, expected):
                return Response(status_code=status.HTTP_403_FORBIDDEN)
        elif not app.state.dev_api:
            return Response(status_code=status.HTTP_503_SERVICE_UNAVAILABLE)
        await run_in_threadpool(initialize_database_state)
        return await call_next(request)

    bearer = HTTPBearer(auto_error=False)

    def get_session(
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    ) -> Session:
        if credentials is None or credentials.scheme.lower() != "bearer":
            return sessions.resolve(None)
        return sessions.resolve(credentials.credentials)

    SessionDependency = Annotated[Session, Depends(get_session)]

    def verify_session_reauthentication(
        session: Session, request: SecurityReauthRequest, identity: IdentityStore,
        allow_revoked: bool = False,
    ) -> None:
        with transaction(db_path, session.key) as connection:
            if allow_revoked:
                owner = _owner_row(connection)
                if (
                    not session.active
                    or session.expires_at <= datetime.now(timezone.utc)
                    or owner is None
                    or owner["owner_id"] != session.owner_id
                ):
                    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "session_expired")
            else:
                _check_session(connection, session)
            owner = _owner_row(connection)
            if owner is None or owner["owner_id"] != session.owner_id:
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_credentials")
            if request.windows_challenge is not None or request.windows_signature is not None:
                binding = identity.windows_binding()
                if request.windows_challenge is None or request.windows_signature is None:
                    raise HTTPException(
                        status.HTTP_400_BAD_REQUEST, "windows_hello_proof_required"
                    )
                if not hello_challenges.verify(
                    b64decode(request.windows_challenge),
                    b64decode(request.windows_signature),
                    session.owner_id,
                    binding["credential_id"],
                    "reauthenticate",
                    binding["public_key"],
                    binding=session.challenge_binding,
                ):
                    raise HTTPException(
                        status.HTTP_401_UNAUTHORIZED, "windows_authentication_failed"
                    )
            elif session.method == "windows":
                raise HTTPException(
                    status.HTTP_400_BAD_REQUEST, "windows_hello_proof_required"
                )
            elif (
                request.password is None
                or unlock_owner_credential(owner, request.password, session.key) is None
            ):
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_credentials")

        policy, _ = (
            identity.passkey_info() if identity.passkeys()
            else ("totp", b"")
        )
        if policy == "totp":
            if request.code is None or not identity.verify_and_consume_totp(
                request.code, credential_id=request.totp_credential_id
            ):
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_mfa_code")
            return
        has_passkey = (
            request.passkey_challenge is not None
            and request.passkey_response is not None
        )
        if policy == "passkey_totp_any" and not has_passkey:
            if request.code is None or not identity.verify_totp_for_any_policy(
                request.code, credential_id=request.totp_credential_id
            ):
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_mfa_code")
            return
        if not has_passkey:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "passkey_proof_required")
        if not identity.verify_passkey_factors(
            request.passkey_response,
            challenge=b64decode(request.passkey_challenge),
            ceremonies=passkey_ceremonies,
            purpose="reauthenticate",
            code=request.code,
            credential_id=request.passkey_credential_id,
            totp_credential_id=request.totp_credential_id,
        ):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "mfa_verification_failed")

    @app.post("/api/v1/owner/security/reauth/challenge", tags=["Owner"])
    @serialized_database_state
    def security_reauthentication_challenge(
        session: SessionDependency, request: SecurityChallengeRequest | None = None
    ) -> dict[str, Any]:
        identity = IdentityStore(identity_path, session.owner_id)
        result: dict[str, Any] = {
            "passkeys": identity.passkeys(),
            "totps": identity.totps(),
            "mfa_policy": read_bootstrap_mfa_policy(db_path),
        }
        try:
            if identity.passkeys():
                hardware_id = identity.passkey_hardware_id(
                    request.passkey_credential_id if request else None
                )
                result["passkey_challenge"] = b64encode(passkey_ceremonies.issue(
                    session.owner_id, "reauthenticate", hardware_id
                ))
                result["passkey_credential_id"] = (
                    request.passkey_credential_id
                    or next(
                        item["id"] for item in identity.passkeys()
                        if item["credential_id"] == b64encode(hardware_id)
                    )
                )
            if session.method == "windows":
                binding = identity.windows_binding()
                result["windows_challenge"] = b64encode(hello_challenges.issue(
                    session.owner_id,
                    binding["credential_id"],
                    "reauthenticate",
                    binding["public_key"],
                    binding["algorithm"],
                    binding=session.challenge_binding,
                ))
                result["windows_credential_id"] = binding["credential_id"]
        except (OSError, RuntimeError, ValueError) as exc:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "credential_challenge_failed"
            ) from exc
        return result

    def owner_status_state() -> tuple[bool, bool, bool]:
        try:
            owner_exists, owner_confirmed = read_bootstrap_status(db_path)
        except DatabaseBootstrapError:
            return False, False, True
        setup_database = Path(f"{db_path}.setup")
        setup_bootstrap = bootstrap_path(setup_database)
        database_exists = db_path.exists() and db_path.stat().st_size > 0
        reset_required = (
            database_exists != owner_exists
            or setup_database.exists()
            or setup_bootstrap.exists()
        )
        return owner_exists, owner_confirmed, reset_required

    @app.get("/api/v1/health", tags=["System"])
    def health() -> dict[str, str | int]:
        return {"status": "ok", "mode": "offline", "pid": os.getpid()}

    @app.post(
        "/api/v1/system/sqlcipher-test",
        response_model=SqlcipherDiagnosticResponse,
        tags=["System"],
    )
    def sqlcipher_test(_: SessionDependency) -> SqlcipherDiagnosticResponse:
        try:
            return SqlcipherDiagnosticResponse(**run_sqlcipher_test())
        except SqlcipherTestError as exc:
            if exc.code == "sqlcipher_engine_unavailable":
                raise HTTPException(
                    status.HTTP_503_SERVICE_UNAVAILABLE, exc.code
                ) from exc
            LOGGER.warning("SQLCipher diagnostic failed: %s", exc.code)
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR, exc.code
            ) from exc

    @app.get(
        "/api/v1/owner/status",
        response_model=OwnerStatusResponse,
        tags=["Owner"],
    )
    @serialized_database_state
    def owner_status() -> OwnerStatusResponse:
        owner_exists, owner_confirmed, reset_required = owner_status_state()
        windows_registered = False
        passkey_registered = False
        passkeys: list[dict[str, str]] = []
        totps: list[dict[str, str]] = []
        removable_passkey_ids: list[str] = []
        removable_totp_ids: list[str] = []
        mfa_policy: Literal["totp", "passkey", "passkey_totp_any", "passkey_totp"] = "totp"
        if owner_exists:
            mfa_policy = read_bootstrap_mfa_policy(db_path)
        if owner_exists and identity_path.exists():
            try:
                identity = IdentityStore(identity_path, _bootstrap_owner_id(db_path))
                windows_registered = identity.has_windows_binding()
                passkeys = identity.passkeys()
                totps = identity.totps()
                removable_passkey_ids = [
                    item["id"] for item in passkeys if identity.can_remove_passkey(item["id"])
                ]
                removable_totp_ids = [
                    item["id"] for item in totps if identity.can_remove_totp(item["id"])
                ]
                try:
                    policy, _ = identity.passkey_info()
                    passkey_registered = True
                    mfa_policy = policy
                except IdentityStoreError:
                    pass
            except WindowsKeyWrapperError as exc:
                raise HTTPException(
                    status.HTTP_503_SERVICE_UNAVAILABLE,
                    "windows_identity_store_unavailable",
                ) from exc
        return OwnerStatusResponse(
            owner_exists=owner_exists,
            owner_confirmed=owner_confirmed,
            reset_required=reset_required,
            windows_registered=windows_registered,
            credential_kind=(
                read_bootstrap_credential_kind(db_path) if owner_exists else "unknown"
            ),
            additional_password_registered=(
                read_additional_password_wrapper(db_path) is not None if owner_exists else False
            ),
            passkey_registered=passkey_registered,
            mfa_policy=mfa_policy,
            passkeys=passkeys,
            totps=totps,
            removable_passkey_ids=removable_passkey_ids,
            removable_totp_ids=removable_totp_ids,
            schema_version=SCHEMA_VERSION,
            identity_version=IDENTITY_VERSION,
            crypto_version=CRYPTO_VERSION,
            backup_format_version=BACKUP_FORMAT_VERSION,
        )

    @app.get("/api/v1/owner/session/status", tags=["Owner"])
    def owner_session_status(session: SessionDependency) -> dict[str, Any]:
        with transaction(db_path, session.key) as connection:
            _check_session(connection, session)
        now = datetime.now(timezone.utc)
        return {
            "active": True,
            "expires_at": session.expires_at.isoformat(),
            "expires_in": max(0, int((session.expires_at - now).total_seconds())),
            "reauthentication_supported": True,
            "refresh_token_supported": False,
        }

    @app.post("/api/v1/owner/session/touch", tags=["Owner"])
    def owner_session_touch(
        request: SessionTouchRequest, session: SessionDependency
    ) -> dict[str, Any]:
        with transaction(db_path, session.key) as connection:
            _check_session(connection, session)
        sessions.touch(session, request.inactivity_minutes)
        now = datetime.now(timezone.utc)
        return {
            "expires_at": session.expires_at.isoformat(),
            "expires_in": max(0, int((session.expires_at - now).total_seconds())),
        }

    @app.post("/api/v1/owner/passkey/login/challenge", tags=["Owner"])
    def passkey_login_challenge(
        request: SecurityChallengeRequest | None = None,
    ) -> dict[str, str | list[dict[str, str]]]:
        try:
            identity = IdentityStore(identity_path, _bootstrap_owner_id(db_path))
            credential_id = identity.passkey_hardware_id(
                request.passkey_credential_id if request else None
            )
            challenge = passkey_ceremonies.issue(
                identity.owner_id, "login", credential_id
            )
        except (OSError, RuntimeError, ValueError, DatabaseBootstrapError) as exc:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "passkey_not_registered"
            ) from exc
        return {
            "credential_id": b64encode(credential_id),
            "challenge": b64encode(challenge),
            "credentials": identity.passkeys(),
        }

    @app.post(
        "/api/v1/owner/passkey/login",
        response_model=SessionResponse,
        tags=["Owner"],
    )
    @serialized_database_state
    def passkey_login(request: PasskeyUnlockRequest) -> SessionResponse:
        try:
            unlocked = unlock_database_key(db_path, request.password)
            if unlocked is None:
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_credentials")
            owner_id, data_key = unlocked
            challenge = b64decode(request.challenge)
            identity = IdentityStore(identity_path, owner_id)
            if not identity.verify_passkey_factors(
                request.response,
                challenge=challenge,
                ceremonies=passkey_ceremonies,
                purpose="login",
                code=request.code,
                credential_id=request.passkey_credential_id,
                totp_credential_id=request.totp_credential_id,
            ):
                raise HTTPException(
                    status.HTTP_401_UNAUTHORIZED, "passkey_authentication_failed"
                )
            with transaction(db_path, data_key) as connection:
                verify_integrity(connection)
                owner = _owner_row(connection)
                if owner is None or not owner["confirmed"] or owner["owner_id"] != owner_id:
                    raise HTTPException(
                        status.HTTP_401_UNAUTHORIZED, "invalid_credentials"
                    )
                audit_recorded = _authentication_audit(
                    connection, owner_id, data_key, "OWNER_PASSKEY_UNLOCKED"
                )
        except HTTPException:
            raise
        except (OSError, RuntimeError, TypeError, ValueError) as exc:
            raise HTTPException(
                status.HTTP_401_UNAUTHORIZED, "passkey_authentication_failed"
            ) from exc
        if not audit_recorded:
            _report_authentication_audit_failure("OWNER_PASSKEY_UNLOCKED")
        return SessionResponse(
            access_token=sessions.issue(owner_id, data_key),
            token_type="bearer",
            expires_in=int(SESSION_LIFETIME.total_seconds()),
            security_warning=None if audit_recorded else "authentication_audit_unavailable",
        )

    @app.post(
        "/api/v1/system/reset-synthetic-database",
        status_code=status.HTTP_204_NO_CONTENT,
        tags=["System"],
    )
    def reset_synthetic_database(request: ResetSyntheticDatabase) -> Response:
        with database_state_lock:
            app.state.marmot_bridge.stop()
            known_files = (
                db_path,
                Path(f"{db_path}-wal"),
                Path(f"{db_path}-shm"),
                Path(f"{db_path}-journal"),
                bootstrap_path(db_path),
                identity_path,
                Path(f"{identity_path}.lock"),
                Path(f"{db_path}.setup"),
                bootstrap_path(Path(f"{db_path}.setup")),
                Path(f"{db_path}.recovery"),
                bootstrap_path(Path(f"{db_path}.recovery")),
                Path(f"{db_path}.replace"),
                bootstrap_path(Path(f"{db_path}.replace")),
                Path(f"{db_path}.replace-old"),
                bootstrap_path(Path(f"{db_path}.replace-old")),
                Path(f"{db_path}.replace-in-progress"),
                Path(f"{db_path}.recovery-in-progress"),
                Path(f"{db_path}.recovery-wal"),
                Path(f"{db_path}.recovery-shm"),
                Path(f"{db_path}.recovery-journal"),
                Path(f"{db_path}.replace-wal"),
                Path(f"{db_path}.replace-shm"),
                Path(f"{db_path}.replace-journal"),
            )
            for candidate in known_files:
                candidate.unlink(missing_ok=True)
            if blobs_dir.is_symlink():
                blobs_dir.unlink()
            elif blobs_dir.exists():
                shutil.rmtree(blobs_dir)
            sessions.clear()
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @app.post(
        "/api/v1/system/reset-revoked-device",
        status_code=status.HTTP_204_NO_CONTENT,
        tags=["System"],
    )
    def reset_revoked_device(
        request: ResetRevokedDevice, session: SessionDependency
    ) -> Response:
        marker_path = nostr_sync.revocation_marker_path(db_path)
        try:
            marker = json.loads(marker_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "revocation_marker_unavailable"
            ) from exc
        if (
            not session.active
            or session.expires_at <= datetime.now(timezone.utc)
            or marker.get("owner_id") != session.owner_id
        ):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "session_expired")
        if db_path.exists():
            with transaction(db_path, session.key) as connection:
                owner = _owner_row(connection)
                if owner is None or owner["owner_id"] != session.owner_id:
                    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "session_expired")
                local = connection.execute(
                    "SELECT device_id, device_epoch FROM causal_local_device "
                    "WHERE owner_id = ?", (session.owner_id,)
                ).fetchone()
                if (
                    local is None
                    or marker.get("device_id") != local["device_id"]
                    or marker.get("device_epoch") != local["device_epoch"]
                ):
                    raise HTTPException(
                        status.HTTP_409_CONFLICT, "revocation_marker_mismatch"
                    )
                tombstone = connection.execute(
                    "SELECT event_id FROM causal_authorization_tombstones "
                    "WHERE owner_id = ? AND device_id = ? AND device_epoch = ? "
                    "AND status = 'REVOKED'",
                    (session.owner_id, local["device_id"], local["device_epoch"]),
                ).fetchone()
                if tombstone is None or tombstone["event_id"] != marker.get("event_id"):
                    raise HTTPException(
                        status.HTTP_409_CONFLICT, "revocation_not_verified"
                    )
            marker["wipe_authorized"] = True
            marker["wipe_complete"] = False
            _write_wipe_marker(marker_path, marker)
        elif marker.get("wipe_authorized") is not True:
            raise HTTPException(status.HTTP_409_CONFLICT, "revocation_not_verified")
        with database_state_lock:
            app.state.marmot_bridge.stop()
            _complete_revoked_wipe(db_path, identity_path, blobs_dir)
            marker["wipe_complete"] = True
            _write_wipe_marker(marker_path, marker)
            sessions.clear()
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @app.post(
        "/api/v1/system/reset-local-device",
        status_code=status.HTTP_204_NO_CONTENT,
        tags=["System"],
    )
    def reset_local_device(
        request: ResetLocalDevice, session: SessionDependency
    ) -> Response:
        identity = IdentityStore(identity_path, session.owner_id)
        verify_session_reauthentication(session, request, identity)
        publish_revocation = app.state.publish_local_revocation
        try:
            app.state.marmot_bridge.diagnostics.write(
                "client.reset.requested",
                revocation_pending=True,
            )
            publish_revocation(session)
        except HTTPException as exc:
            app.state.marmot_bridge.diagnostics.write(
                "client.reset.publish_failed",
                code=str(exc.detail),
            )
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "local_revocation_publish_failed",
            ) from exc
        with database_state_lock:
            app.state.marmot_bridge.diagnostics.write(
                "client.reset.wiping",
                revocation_published=True,
            )
            app.state.marmot_bridge.stop()
            _complete_revoked_wipe(db_path, identity_path, blobs_dir)
            revocation_marker_path.unlink(missing_ok=True)
            sessions.clear()
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @app.post("/api/v1/owner/windows/register/challenge", tags=["Owner"])
    def windows_registration_challenge(
        request: WindowsLoginChallengeRequest, session: SessionDependency
    ) -> dict[str, str]:
        try:
            credential_id = str(uuid.UUID(request.credential_id))
            public_key = b64decode(request.public_key)
            challenge = hello_challenges.issue(
                session.owner_id, credential_id, "register", public_key,
                "rsa-pkcs1-sha256",
            )
        except (ValueError, RuntimeError) as exc:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, "windows_credential_invalid"
            ) from exc
        return {"challenge": b64encode(challenge)}

    @app.post("/api/v1/owner/windows/register", tags=["Owner"])
    @serialized_database_state
    def register_windows_credential(
        request: WindowsCredentialRegistration, session: SessionDependency
    ) -> dict[str, str | None]:
        try:
            credential_id = str(uuid.UUID(request.credential_id))
            public_key = b64decode(request.public_key)
            signature = b64decode(request.signature)
            challenge = b64decode(request.challenge)
        except (ValueError, TypeError) as exc:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, "windows_credential_invalid"
            ) from exc
        if not hello_challenges.verify(
            challenge, signature, session.owner_id, credential_id, "register",
            public_key,
        ):
            raise HTTPException(
                status.HTTP_401_UNAUTHORIZED, "windows_hello_verification_failed"
            )
        with transaction(db_path, session.key) as connection:
            owner = _owner_row(connection)
            if (
                owner is None or not owner["confirmed"]
                or owner["owner_id"] != session.owner_id
            ):
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_credentials")
            seed = decrypt_bytes(
                session.key,
                owner["totp_ciphertext"],
                f"owner-totp:{owner['owner_id']}".encode(),
            ).decode()
            last_step = owner["last_totp_step"]
        identity = IdentityStore(identity_path, session.owner_id)
        try:
            if not identity_path.exists():
                identity.create(seed, last_totp_step=last_step)
            try:
                identity.passkey_info()
            except IdentityStoreError:
                if request.code is None or not identity.verify_and_consume_totp(
                    request.code,
                    credential_id=request.totp_credential_id,
                ):
                    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_mfa_code")
            else:
                policy, _ = identity.passkey_info()
                if (
                    policy == "passkey_totp_any"
                    and (
                        request.passkey_challenge is None
                        or request.passkey_response is None
                    )
                ):
                    if request.code is None or not identity.verify_totp_for_any_policy(
                        request.code,
                        credential_id=request.totp_credential_id,
                    ):
                        raise HTTPException(
                            status.HTTP_401_UNAUTHORIZED, "invalid_mfa_code"
                        )
                elif request.passkey_challenge is None or request.passkey_response is None:
                    raise HTTPException(
                        status.HTTP_400_BAD_REQUEST, "passkey_proof_required"
                    )
                elif not identity.verify_passkey_factors(
                    request.passkey_response,
                    challenge=b64decode(request.passkey_challenge),
                    ceremonies=passkey_ceremonies,
                    purpose="reauthenticate",
                    code=request.code,
                    credential_id=request.passkey_credential_id,
                    totp_credential_id=request.totp_credential_id,
                ):
                    raise HTTPException(
                        status.HTTP_401_UNAUTHORIZED, "passkey_authentication_failed"
                    )
            protected_key, wrapped_dek = create_windows_dek_envelope(
                session.key, session.owner_id, credential_id
            )
            identity.install_windows_binding(
                credential_id, public_key, "rsa-pkcs1-sha256",
                protected_key, wrapped_dek,
            )
        except FileExistsError as exc:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "windows_credential_already_registered"
            ) from exc
        except (OSError, RuntimeError, ValueError) as exc:
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE, "windows_identity_store_unavailable"
            ) from exc
        with transaction(db_path, session.key) as connection:
            audit_recorded = _authentication_audit(
                connection, session.owner_id, session.key, "WINDOWS_AUTHENTICATOR_REGISTERED"
            )
        if not audit_recorded:
            _report_authentication_audit_failure("WINDOWS_AUTHENTICATOR_REGISTERED")
        sessions.promote_to_windows(session)
        return {
            "security_warning": (
                None if audit_recorded else "authentication_audit_unavailable"
            )
        }

    @app.post("/api/v1/owner/windows/login/challenge", tags=["Owner"])
    def windows_login_challenge() -> dict[str, str]:
        try:
            identity = IdentityStore(identity_path, _bootstrap_owner_id(db_path))
            binding = identity.windows_binding()
            challenge = hello_challenges.issue(
                identity.owner_id, binding["credential_id"], "login",
                binding["public_key"], binding["algorithm"],
            )
        except WindowsKeyWrapperError as exc:
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "windows_identity_store_unavailable",
            ) from exc
        except (
            InvalidTag,
            OSError,
            ValueError,
            IdentityStoreError,
            DatabaseBootstrapError,
        ) as exc:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "windows_authenticator_not_registered"
            ) from exc
        response = {
            "credential_id": binding["credential_id"],
            "challenge": b64encode(challenge),
        }
        try:
            _, passkey_id = identity.passkey_info()
            passkey_challenge = passkey_ceremonies.issue(
                identity.owner_id, "login", passkey_id
            )
            response["passkey_credential_id"] = b64encode(passkey_id)
            response["passkey_challenge"] = b64encode(passkey_challenge)
        except IdentityStoreError:
            pass
        return response

    @app.post("/api/v1/owner/windows/login", response_model=SessionResponse, tags=["Owner"])
    @serialized_database_state
    def windows_login(request: WindowsLoginRequest) -> SessionResponse:
        try:
            owner_id = _bootstrap_owner_id(db_path)
            identity = IdentityStore(identity_path, owner_id)
            login = WindowsLogin(identity, hello_challenges)
            challenge = b64decode(request.challenge)
            signature = b64decode(request.signature)
        except (OSError, ValueError, IdentityStoreError, DatabaseBootstrapError) as exc:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "windows_authenticator_not_registered"
            ) from exc
        audit_recorded = True

        def issue_session(authenticated_owner: str, data_key: bytes) -> str:
            nonlocal audit_recorded
            with transaction(db_path, data_key) as connection:
                verify_integrity(connection)
                owner = _owner_row(connection)
                if (
                    owner is None or not owner["confirmed"]
                    or owner["owner_id"] != authenticated_owner
                ):
                    raise HTTPException(
                        status.HTTP_401_UNAUTHORIZED, "windows_identity_mismatch"
                    )
                audit_recorded = _authentication_audit(
                    connection, authenticated_owner, data_key, "WINDOWS_OWNER_UNLOCKED"
                )
            if not audit_recorded:
                _report_authentication_audit_failure("WINDOWS_OWNER_UNLOCKED")
            return sessions.issue(authenticated_owner, data_key, "windows")

        try:
            passkey_challenge = (
                b64decode(request.passkey_challenge)
                if request.passkey_challenge is not None else None
            )
            token = login.authenticate(
                challenge,
                signature,
                request.code,
                issue_session,
                passkey_response=request.passkey_response,
                passkey_challenge=passkey_challenge,
                passkey_ceremonies=passkey_ceremonies,
                passkey_credential_id=request.passkey_credential_id,
                totp_credential_id=request.totp_credential_id,
            )
        except WindowsAuthenticationError as exc:
            raise HTTPException(
                status.HTTP_401_UNAUTHORIZED, "windows_authentication_failed"
            ) from exc
        except (OSError, RuntimeError, ValueError) as exc:
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE, "windows_identity_store_unavailable"
            ) from exc
        return SessionResponse(
            access_token=token,
            token_type="bearer",
            expires_in=int(SESSION_LIFETIME.total_seconds()),
            security_warning=None if audit_recorded else "authentication_audit_unavailable",
        )

    @app.post("/api/v1/owner/password/challenge", tags=["Owner"])
    @serialized_database_state
    def additional_password_challenge(session: SessionDependency) -> dict[str, str]:
        try:
            identity = IdentityStore(identity_path, session.owner_id)
            binding = identity.windows_binding()
            challenge = hello_challenges.issue(
                session.owner_id, binding["credential_id"], "reauthenticate",
                binding["public_key"], binding["algorithm"],
                binding=session.challenge_binding,
            )
        except (OSError, RuntimeError, ValueError) as exc:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "windows_authenticator_not_registered"
            ) from exc
        return {"credential_id": binding["credential_id"], "challenge": b64encode(challenge)}

    @app.post("/api/v1/owner/security/passkey/challenge", tags=["Owner"])
    @serialized_database_state
    def add_passkey_challenge(session: SessionDependency) -> dict[str, str]:
        try:
            challenge = passkey_ceremonies.issue(
                session.owner_id, "register", session.challenge_binding
            )
        except RuntimeError as exc:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS, "credential_challenge_limit"
            ) from exc
        return {"owner_id": session.owner_id, "challenge": b64encode(challenge)}

    @app.post("/api/v1/owner/security/passkeys", tags=["Owner"])
    @serialized_database_state
    def add_passkey(request: AddPasskeyRequest, session: SessionDependency) -> dict[str, str]:
        identity = IdentityStore(identity_path, session.owner_id)
        verify_session_reauthentication(session, request, identity)
        try:
            credential = passkey_ceremonies.register(
                request.response,
                challenge=b64decode(request.challenge),
                owner_id=session.owner_id,
                binding=session.challenge_binding,
            )
            credential_id = identity.add_passkey(
                credential, request.label, request.new_policy
            )
        except FileExistsError as exc:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "passkey_already_registered"
            ) from exc
        except (TypeError, ValueError) as exc:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, "passkey_registration_failed"
            ) from exc
        with transaction(db_path, session.key) as connection:
            if request.new_policy:
                connection.execute(
                    "INSERT OR REPLACE INTO metadata(key, value) VALUES (?, ?)",
                    (IDENTITY_POLICY_KEY, request.new_policy),
                )
            audit_recorded = _authentication_audit(
                connection,
                session.owner_id,
                session.key,
                "PASSKEY_CREDENTIAL_ADDED",
            )
        if not audit_recorded:
            _report_authentication_audit_failure("PASSKEY_CREDENTIAL_ADDED")
        if request.new_policy:
            with transaction(db_path, session.key) as connection:
                owner = _owner_row(connection)
                write_bootstrap(
                    db_path,
                    owner_id=session.owner_id,
                    salt=bytes(owner["kdf_salt"]),
                    wrapped_key=bytes(owner["wrapped_key"]),
                    owner_confirmed=True,
                    credential_kind=read_bootstrap_credential_kind(db_path),
                    additional_password=read_additional_password_wrapper(db_path),
                    mfa_policy=request.new_policy,
                )
        recovery_record = identity.passkey_recovery_record(credential_id)
        recovery_key = encode_portable_passkey_recovery_key(recovery_record)
        sessions.clear()
        return {
            "credential_id": credential_id,
            "recovery_key": recovery_key,
        }

    def validate_passkey_recovery_record(
        record: Any,
    ) -> tuple[PasskeyCredential, str, str]:
        if (
            not isinstance(record, dict)
            or record.get("version") != 1
            or not isinstance(record.get("owner_id"), str)
            or not isinstance(record.get("label"), str)
            or type(record.get("sign_count")) is not int
            or type(record.get("backup_eligible")) is not bool
            or not isinstance(record.get("credential_data"), str)
        ):
            raise ValueError("Invalid passkey recovery record.")
        owner_id = str(uuid.UUID(record["owner_id"]))
        credential = PasskeyCredential(
            b64decode(record["credential_data"]),
            record["sign_count"],
            record["backup_eligible"],
        )
        AttestedCredentialData(credential.data)
        return credential, record["label"], owner_id

    def encode_portable_passkey_recovery_key(record: dict[str, Any]) -> str:
        payload = json.dumps(
            record, sort_keys=True, separators=(",", ":")
        ).encode()
        return "LLPK1." + b64encode(payload)

    def open_portable_passkey_recovery_key(
        recovery_key: str,
    ) -> tuple[PasskeyCredential, str, str]:
        normalized = re.sub(r"\s+", "", recovery_key)
        if not normalized.startswith("LLPK1."):
            raise ValueError("Legacy recovery key requires an active session.")
        return validate_passkey_recovery_record(
            json.loads(b64decode(normalized.removeprefix("LLPK1.")))
        )

    def open_passkey_recovery_key(
        recovery_key: str, session: Session
    ) -> tuple[PasskeyCredential, str, str]:
        try:
            try:
                return open_portable_passkey_recovery_key(recovery_key)
            except ValueError:
                record = decrypt_json(
                    hmac.digest(
                        session.key,
                        b"lifeledger-passkey-recovery-key-v1:" + session.owner_id.encode(),
                        "sha256",
                    ),
                    b64decode(re.sub(r"\s+", "", recovery_key)),
                    b"lifeledger-passkey-recovery-v1",
                )
            credential, label, owner_id = validate_passkey_recovery_record(record)
            if owner_id != session.owner_id:
                raise ValueError("Recovery key belongs to another owner.")
            return credential, label, owner_id
        except (InvalidTag, TypeError, ValueError, KeyError, UnicodeError) as exc:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, "invalid_passkey_recovery_key"
            ) from exc

    @app.post(
        "/api/v1/owner/security/passkeys/restore/challenge", tags=["Owner"]
    )
    @serialized_database_state
    def restore_passkey_challenge(
        request: RestorePasskeyChallengeRequest, session: SessionDependency
    ) -> dict[str, str]:
        credential, _, owner_id = open_passkey_recovery_key(
            request.recovery_key, session
        )
        if owner_id != session.owner_id:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, "invalid_passkey_recovery_key"
            )
        try:
            credential_id = AttestedCredentialData(credential.data).credential_id
            challenge = passkey_ceremonies.issue(
                session.owner_id, "reauthenticate", credential_id
            )
        except (RuntimeError, TypeError, ValueError) as exc:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, "invalid_passkey_recovery_key"
            ) from exc
        return {
            "credential_id": b64encode(credential_id),
            "challenge": b64encode(challenge),
        }

    @app.post("/api/v1/owner/security/passkeys/restore", tags=["Owner"])
    @serialized_database_state
    def restore_passkey(
        request: RestorePasskeyRequest, session: SessionDependency
    ) -> dict[str, str]:
        identity = IdentityStore(identity_path, session.owner_id)
        credential, recovery_label, owner_id = open_passkey_recovery_key(
            request.recovery_key, session
        )
        if owner_id != session.owner_id:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, "invalid_passkey_recovery_key"
            )
        hardware_id = AttestedCredentialData(credential.data).credential_id
        already_registered = any(
            item["credential_id"] == b64encode(hardware_id)
            for item in identity.passkeys()
        )
        try:
            sign_count = passkey_ceremonies.authenticate(
                request.response,
                challenge=b64decode(request.challenge),
                owner_id=session.owner_id,
                purpose="reauthenticate",
                binding=hardware_id,
                credential=credential,
            )
        except (TypeError, ValueError) as exc:
            raise HTTPException(
                status.HTTP_401_UNAUTHORIZED, "passkey_authentication_failed"
            ) from exc
        verify_session_reauthentication(session, request, identity)
        try:
            if already_registered:
                credential_id = identity.reconnect_passkey(
                    credential, request.label or recovery_label, sign_count
                )
            else:
                credential_id = identity.add_passkey(
                    PasskeyCredential(
                        credential.data, sign_count, credential.backup_eligible
                    ),
                    request.label or recovery_label,
                    request.new_policy,
                )
        except ValueError as exc:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, "passkey_restoration_failed"
            ) from exc
        with transaction(db_path, session.key) as connection:
            if request.new_policy:
                connection.execute(
                    "INSERT OR REPLACE INTO metadata(key, value) VALUES (?, ?)",
                    (IDENTITY_POLICY_KEY, request.new_policy),
                )
            audit_recorded = _authentication_audit(
                connection,
                session.owner_id,
                session.key,
                "PASSKEY_CREDENTIAL_RESTORED",
            )
        if not audit_recorded:
            _report_authentication_audit_failure("PASSKEY_CREDENTIAL_RESTORED")
        if request.new_policy:
            with transaction(db_path, session.key) as connection:
                owner = _owner_row(connection)
                write_bootstrap(
                    db_path,
                    owner_id=session.owner_id,
                    salt=bytes(owner["kdf_salt"]),
                    wrapped_key=bytes(owner["wrapped_key"]),
                    owner_confirmed=True,
                    credential_kind=read_bootstrap_credential_kind(db_path),
                    additional_password=read_additional_password_wrapper(db_path),
                    mfa_policy=request.new_policy,
                )
        sessions.clear()
        recovery_record = identity.passkey_recovery_record(credential_id)
        return {
            "credential_id": credential_id,
            "recovery_key": encode_portable_passkey_recovery_key(recovery_record),
        }

    @app.delete("/api/v1/owner/security/passkeys/{credential_id}", tags=["Owner"])
    @serialized_database_state
    def remove_passkey(
        credential_id: str,
        request: RemoveCredentialRequest,
        session: SessionDependency,
    ) -> Response:
        if request.credential_id is not None and credential_id != request.credential_id:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "credential_id_mismatch")
        identity = IdentityStore(identity_path, session.owner_id)
        verify_session_reauthentication(session, request, identity)
        try:
            identity.remove_passkey(credential_id)
        except KeyError as exc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "passkey_not_found") from exc
        except ValueError as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, "required_factor_cannot_be_removed") from exc
        with transaction(db_path, session.key) as connection:
            audit_recorded = _authentication_audit(
                connection,
                session.owner_id,
                session.key,
                "PASSKEY_CREDENTIAL_REMOVED",
            )
        if not audit_recorded:
            _report_authentication_audit_failure("PASSKEY_CREDENTIAL_REMOVED")
        sessions.clear()
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @app.post(
        "/api/v1/owner/security/passkeys/{credential_id}/recovery",
        tags=["Owner"],
    )
    def passkey_recovery_key(
        credential_id: str,
        request: SecurityReauthRequest,
        session: SessionDependency,
    ) -> dict[str, str]:
        identity = IdentityStore(identity_path, session.owner_id)
        verify_session_reauthentication(session, request, identity)
        try:
            record = identity.passkey_recovery_record(credential_id)
        except ValueError as exc:
            raise HTTPException(
                status.HTTP_404_NOT_FOUND, "passkey_not_found"
            ) from exc
        with transaction(db_path, session.key) as connection:
            audit_recorded = _authentication_audit(
                connection,
                session.owner_id,
                session.key,
                "PASSKEY_RECOVERY_KEY_VIEWED",
            )
        if not audit_recorded:
            _report_authentication_audit_failure("PASSKEY_RECOVERY_KEY_VIEWED")
        return {"recovery_key": encode_portable_passkey_recovery_key(record)}

    @app.post("/api/v1/owner/security/totp/options", tags=["Owner"])
    def add_totp_options(session: SessionDependency) -> dict[str, str]:
        with transaction(db_path, session.key) as connection:
            owner = _owner_row(connection)
            if owner is None or owner["owner_id"] != session.owner_id:
                raise HTTPException(
                    status.HTTP_401_UNAUTHORIZED, "invalid_credentials"
                )
            owner_created = connection.execute(
                "SELECT event_id, payload FROM audit WHERE owner_id = ? "
                "AND event_type = 'OWNER_CREATED' ORDER BY rowid ASC LIMIT 1",
                (session.owner_id,),
            ).fetchone()
            display_name = session.owner_id
            if owner_created is not None:
                try:
                    display_name = _open(
                        session.key,
                        "audit",
                        owner_created["event_id"],
                        owner_created["payload"],
                    )["display_name"]
                except (KeyError, ValueError, TypeError):
                    pass
        secret = pyotp.random_base32()
        credential_id = str(uuid.uuid4())
        return {
            "credential_id": credential_id,
            "secret": secret,
            "uri": pyotp.TOTP(secret).provisioning_uri(
                name=display_name, issuer_name="LifeLedger"
            ),
        }

    @app.post("/api/v1/owner/security/totps", tags=["Owner"])
    @serialized_database_state
    def add_totp(request: AddTotpRequest, session: SessionDependency) -> dict[str, str]:
        identity = IdentityStore(identity_path, session.owner_id)
        confirmation_step = _totp_step(
            request.secret, request.confirmation_code, None
        )
        if confirmation_step is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_new_totp_code")
        verify_session_reauthentication(session, request, identity)
        try:
            credential_id = identity.add_totp(
                request.secret, request.label,
                credential_id=request.credential_id,
                last_totp_step=confirmation_step,
                new_policy=request.new_policy,
                restore_existing=request.restore_existing,
            )
        except ValueError as exc:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "totp_registration_failed"
            ) from exc
        with transaction(db_path, session.key) as connection:
            if request.new_policy:
                connection.execute(
                    "INSERT OR REPLACE INTO metadata(key, value) VALUES (?, ?)",
                    (IDENTITY_POLICY_KEY, request.new_policy),
                )
            audit_recorded = _authentication_audit(
                connection,
                session.owner_id,
                session.key,
                "TOTP_CREDENTIAL_ADDED",
            )
        if not audit_recorded:
            _report_authentication_audit_failure("TOTP_CREDENTIAL_ADDED")
        if request.new_policy:
            with transaction(db_path, session.key) as connection:
                owner = _owner_row(connection)
                write_bootstrap(
                    db_path,
                    owner_id=session.owner_id,
                    salt=bytes(owner["kdf_salt"]),
                    wrapped_key=bytes(owner["wrapped_key"]),
                    owner_confirmed=True,
                    credential_kind=read_bootstrap_credential_kind(db_path),
                    additional_password=read_additional_password_wrapper(db_path),
                    mfa_policy=request.new_policy,
                )
        sessions.clear()
        return {"credential_id": credential_id}

    @app.delete("/api/v1/owner/security/totps/{credential_id}", tags=["Owner"])
    @serialized_database_state
    def remove_totp(
        credential_id: str,
        request: RemoveCredentialRequest,
        session: SessionDependency,
    ) -> Response:
        if request.credential_id is not None and credential_id != request.credential_id:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "credential_id_mismatch")
        identity = IdentityStore(identity_path, session.owner_id)
        verify_session_reauthentication(session, request, identity)
        try:
            identity.remove_totp(credential_id)
        except KeyError as exc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "totp_not_found") from exc
        except ValueError as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, "required_factor_cannot_be_removed") from exc
        with transaction(db_path, session.key) as connection:
            audit_recorded = _authentication_audit(
                connection,
                session.owner_id,
                session.key,
                "TOTP_CREDENTIAL_REMOVED",
            )
        if not audit_recorded:
            _report_authentication_audit_failure("TOTP_CREDENTIAL_REMOVED")
        sessions.clear()
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @app.post("/api/v1/owner/password/change", status_code=204, tags=["Owner"])
    @serialized_database_state
    def change_password(request: ChangePasswordRequest, session: SessionDependency) -> Response:
        identity = IdentityStore(identity_path, session.owner_id)
        verify_session_reauthentication(session, request, identity)
        credential_kind = read_bootstrap_credential_kind(db_path)
        old_additional = read_additional_password_wrapper(db_path)
        if credential_kind == "unknown" and old_additional is not None:
            credential_kind = "recovery"
        salt, wrapped = create_database_key_wrapper(
            session.owner_id, request.new_password, session.key
        )
        if credential_kind == "password":
            previous_bootstrap = bootstrap_path(db_path).read_bytes()
            try:
                with transaction(db_path, session.key) as connection:
                    owner = _owner_row(connection)
                    if owner is None or owner["owner_id"] != session.owner_id:
                        raise HTTPException(
                            status.HTTP_401_UNAUTHORIZED, "invalid_credentials"
                        )
                    connection.execute(
                        "UPDATE identity_owner SET password_hash = ?, kdf_salt = ?, "
                        "wrapped_key = ? WHERE owner_id = ?",
                        (
                            hash_password(request.new_password),
                            salt,
                            wrapped,
                            session.owner_id,
                        ),
                    )
                    _audit(
                        connection,
                        session.owner_id,
                        session.key,
                        "OWNER_PASSWORD_CHANGED",
                        {},
                    )
                    write_bootstrap(
                        db_path,
                        owner_id=session.owner_id,
                        salt=salt,
                        wrapped_key=wrapped,
                        owner_confirmed=True,
                        credential_kind="password",
                        mfa_policy=read_bootstrap_mfa_policy(db_path),
                    )
            except Exception:
                bootstrap_path(db_path).write_bytes(previous_bootstrap)
                raise
        elif credential_kind == "recovery":
            previous_bootstrap = bootstrap_path(db_path).read_bytes()
            if old_additional is None and request.current_password == request.new_password:
                raise HTTPException(
                    status.HTTP_400_BAD_REQUEST, "password_unchanged"
                )
            try:
                with transaction(db_path, session.key) as connection:
                    owner = _owner_row(connection)
                    if owner is None or owner["owner_id"] != session.owner_id:
                        raise HTTPException(
                            status.HTTP_401_UNAUTHORIZED, "invalid_credentials"
                        )
                    if session.method != "windows" and old_additional is not None and (
                        request.current_password is None
                        or unlock_owner_credential(
                            owner, request.current_password, session.key
                        ) is None
                    ):
                        raise HTTPException(
                            status.HTTP_401_UNAUTHORIZED, "invalid_current_password"
                        )
                    _audit(
                        connection,
                        session.owner_id,
                        session.key,
                        "OWNER_PASSWORD_CHANGED",
                        {},
                    )
                    write_bootstrap(
                        db_path,
                        owner_id=session.owner_id,
                        salt=bytes(owner["kdf_salt"]),
                        wrapped_key=bytes(owner["wrapped_key"]),
                        owner_confirmed=True,
                        credential_kind="recovery",
                        additional_password={
                            "salt": b64encode(salt),
                            "wrapped_dek": b64encode(wrapped),
                        },
                        mfa_policy=read_bootstrap_mfa_policy(db_path),
                    )
            except Exception:
                bootstrap_path(db_path).write_bytes(previous_bootstrap)
                raise
        else:
            raise HTTPException(status.HTTP_409_CONFLICT, "password_change_not_supported")
        sessions.clear()
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @app.post("/api/v1/owner/security/mfa-policy", status_code=204, tags=["Owner"])
    @serialized_database_state
    def upgrade_mfa_policy(
        request: MfaPolicyUpgradeRequest, session: SessionDependency
    ) -> Response:
        identity = IdentityStore(identity_path, session.owner_id)
        verify_session_reauthentication(session, request, identity)
        try:
            identity.set_policy(request.new_policy)
        except ValueError as exc:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "mfa_policy_cannot_be_weakened"
            ) from exc
        with transaction(db_path, session.key) as connection:
            connection.execute(
                "INSERT OR REPLACE INTO metadata(key, value) VALUES (?, ?)",
                (IDENTITY_POLICY_KEY, request.new_policy),
            )
            audit_recorded = _authentication_audit(
                connection, session.owner_id, session.key, "MFA_POLICY_UPGRADED"
            )
            owner = _owner_row(connection)
            write_bootstrap(
                db_path,
                owner_id=session.owner_id,
                salt=bytes(owner["kdf_salt"]),
                wrapped_key=bytes(owner["wrapped_key"]),
                owner_confirmed=True,
                credential_kind=read_bootstrap_credential_kind(db_path),
                additional_password=read_additional_password_wrapper(db_path),
                mfa_policy=request.new_policy,
            )
        if not audit_recorded:
            _report_authentication_audit_failure("MFA_POLICY_UPGRADED")
        sessions.clear()
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @app.post("/api/v1/backup/windows/challenge", tags=["Backup"])
    @serialized_database_state
    def restore_windows_challenge(session: SessionDependency) -> dict[str, str]:
        if session.method != "windows":
            raise HTTPException(status.HTTP_409_CONFLICT, "windows_session_required")
        with transaction(db_path, session.key) as connection:
            _authorize(connection, session, "Backup", "restore")
        try:
            binding = IdentityStore(identity_path, session.owner_id).windows_binding()
            challenge = hello_challenges.issue(
                session.owner_id, binding["credential_id"], "restore",
                binding["public_key"], binding["algorithm"], binding=session.challenge_binding,
            )
        except (OSError, RuntimeError, ValueError) as exc:
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE, "windows_identity_store_unavailable"
            ) from exc
        return {"credential_id": binding["credential_id"], "challenge": b64encode(challenge)}

    @app.post("/api/v1/backup/passkey/challenge", tags=["Backup"])
    @serialized_database_state
    def restore_passkey_challenge(
        request: SecurityChallengeRequest, session: SessionDependency
    ) -> dict[str, Any]:
        with transaction(db_path, session.key) as connection:
            _authorize(connection, session, "Backup", "restore")
        try:
            identity = IdentityStore(identity_path, session.owner_id)
            credential_id = identity.passkey_hardware_id(
                request.passkey_credential_id
            )
            challenge = passkey_ceremonies.issue(
                session.owner_id, "reauthenticate", credential_id
            )
        except (OSError, RuntimeError, ValueError) as exc:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "passkey_not_registered"
            ) from exc
        return {
            "credential_id": b64encode(credential_id),
            "challenge": b64encode(challenge),
            "credentials": identity.passkeys(),
        }

    @app.post("/api/v1/owner/password", tags=["Owner"])
    @serialized_database_state
    def add_owner_password(
        request: AdditionalPasswordRegistration, session: SessionDependency
    ) -> dict[str, str | None]:
        try:
            identity = IdentityStore(identity_path, session.owner_id)
            verify_session_reauthentication(
                session,
                SecurityReauthRequest(
                    password=request.password_proof,
                    windows_challenge=request.windows_challenge or request.challenge,
                    windows_signature=request.windows_signature or request.signature,
                    passkey_credential_id=request.passkey_credential_id,
                    passkey_challenge=request.passkey_challenge,
                    passkey_response=request.passkey_response,
                    totp_credential_id=request.totp_credential_id,
                    code=request.code,
                ),
                identity,
            )
            if read_bootstrap_credential_kind(db_path) != "recovery":
                raise HTTPException(status.HTTP_409_CONFLICT, "password_setup_not_available")
            if read_additional_password_wrapper(db_path) is not None:
                raise HTTPException(status.HTTP_409_CONFLICT, "password_already_registered")
            if unlock_database_key(db_path, request.password) is not None:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "password_matches_recovery")
            with transaction(db_path, session.key) as connection:
                owner = _owner_row(connection)
                if owner is None or not owner["confirmed"] or owner["owner_id"] != session.owner_id:
                    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_credentials")
                owner_salt = bytes(owner["kdf_salt"])
                owner_wrapped = bytes(owner["wrapped_key"])
            salt, wrapped = create_database_key_wrapper(session.owner_id, request.password, session.key)
            opened = decrypt_bytes(
                derive_key(request.password, salt), wrapped,
                f"owner-key:{session.owner_id}".encode(),
            )
            if not hmac.compare_digest(opened, session.key):
                raise RuntimeError("New password wrapper verification failed.")
            write_bootstrap(
                db_path, owner_id=session.owner_id, salt=owner_salt,
                wrapped_key=owner_wrapped, owner_confirmed=True,
                credential_kind="recovery",
                additional_password={"salt": b64encode(salt), "wrapped_dek": b64encode(wrapped)},
                mfa_policy=read_bootstrap_mfa_policy(db_path),
            )
            with transaction(db_path, session.key) as connection:
                audit_recorded = _authentication_audit(
                    connection, session.owner_id, session.key, "OWNER_PASSWORD_ADDED"
                )
        except HTTPException:
            raise
        except (OSError, RuntimeError, ValueError) as exc:
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE, "password_registration_failed"
            ) from exc
        if not audit_recorded:
            _report_authentication_audit_failure("OWNER_PASSWORD_ADDED")
        return {"security_warning": None if audit_recorded else "authentication_audit_unavailable"}

    @app.post(
        "/api/v1/owner/setup",
        status_code=status.HTTP_201_CREATED,
        response_model=OwnerSetupResponse,
        tags=["Owner"],
    )
    def setup_owner(request: OwnerSetup) -> OwnerSetupResponse:
        return create_owner(
            request.display_name, request.password, "password", request.mfa_policy,
            recovery_totp_secret=request.recovery_totp_secret,
            passkey_recovery_key=request.passkey_recovery_key,
        )

    @app.post(
        "/api/v1/owner/setup/windows",
        status_code=status.HTTP_201_CREATED,
        response_model=WindowsOwnerSetupResponse,
        tags=["Owner"],
    )
    def setup_windows_owner(request: WindowsOwnerSetup) -> WindowsOwnerSetupResponse:
        # Das Recovery-Secret ersetzt das Passwort als Recovery-Wrapper des DEK;
        # Windows Hello wird nach der TOTP-Bestätigung als weiterer Wrapper registriert.
        raw = base64.b32encode(secrets.token_bytes(17)).decode().rstrip("=")
        recovery_secret = "-".join(raw[index:index + 4] for index in range(0, len(raw), 4))
        created = create_owner(
            request.display_name, recovery_secret, "recovery", request.mfa_policy,
            recovery_totp_secret=request.recovery_totp_secret,
            passkey_recovery_key=request.passkey_recovery_key,
        )
        return WindowsOwnerSetupResponse(
            **created.model_dump(), recovery_secret=recovery_secret
        )

    def create_owner(
        display_name: str, password: str,
        credential_kind: Literal["password", "recovery"],
        mfa_policy: Literal["totp", "passkey", "passkey_totp_any", "passkey_totp"] = "totp",
        recovery_totp_secret: str | None = None,
        passkey_recovery_key: str | None = None,
    ) -> OwnerSetupResponse:
        with database_state_lock:
            exists, _, reset_required = owner_status_state()
            if exists:
                raise HTTPException(status.HTTP_409_CONFLICT, "owner_already_exists")
            if reset_required:
                raise HTTPException(
                    status.HTTP_409_CONFLICT, "synthetic_database_reset_required"
                )
            recovered_passkey = None
            if passkey_recovery_key:
                recovered_passkey, _, recovered_owner_id = open_portable_passkey_recovery_key(
                    passkey_recovery_key
                )
                owner_id = recovered_owner_id
            else:
                owner_id = str(uuid.uuid4())
            data_key = new_data_key()
            salt, wrapped_key = create_database_key_wrapper(
                owner_id, password, data_key
            )
            totp_secret = (
                recovery_totp_secret.strip().upper()
                if recovery_totp_secret else pyotp.random_base32()
            )
            if not re.fullmatch(r"[A-Z2-7]{32}", totp_secret):
                raise HTTPException(
                    status.HTTP_400_BAD_REQUEST, "invalid_totp_recovery_key"
                )
            totp_ciphertext = encrypt_bytes(
                data_key, totp_secret.encode(), f"owner-totp:{owner_id}".encode()
            )
            setup_database = Path(f"{db_path}.setup")
            setup_bootstrap = bootstrap_path(setup_database)
            if setup_database.exists() or setup_bootstrap.exists():
                raise HTTPException(
                    status.HTTP_409_CONFLICT, "synthetic_database_reset_required"
                )
            staged = initialize_database(setup_database, data_key)
            try:
                staged.execute(
                    "INSERT INTO identity_owner(owner_id, password_hash, kdf_salt, "
                    "wrapped_key, totp_ciphertext, confirmed, last_totp_step) "
                    "VALUES (?, ?, ?, ?, ?, 0, NULL)",
                    (
                        owner_id,
                        hash_password(password),
                        salt,
                        wrapped_key,
                        totp_ciphertext,
                    ),
                )
                consent_id = str(uuid.uuid4())
                consent_payload = {
                    "owner_id": owner_id,
                    "resource_types": [
                        "Patient",
                        "Coverage",
                        "DocumentReference",
                        "MedicationStatement",
                        "Backup",
                    ],
                    "operations": ["read", "write", "create", "restore"],
                    "purpose": "health_record",
                }
                staged.execute(
                    "INSERT INTO consent(consent_id, owner_id, status, payload) "
                    "VALUES (?, ?, 'ACTIVE', ?)",
                    (
                        consent_id,
                        owner_id,
                        _seal(data_key, "consent", consent_id, consent_payload),
                    ),
                )
                grant_id = str(uuid.uuid4())
                capability_payload = {
                    "owner_id": owner_id,
                    "capabilities": [
                        "READ_PATIENT",
                        "WRITE_PATIENT",
                        "READ_COVERAGE",
                        "WRITE_COVERAGE",
                        "READ_DOCUMENT",
                        "WRITE_DOCUMENT",
                        "READ_MEDICATION",
                        "WRITE_MEDICATION",
                        "CREATE_BACKUP",
                        "RESTORE_BACKUP",
                    ],
                }
                staged.execute(
                    "INSERT INTO capability_grants(grant_id, owner_id, status, payload) "
                    "VALUES (?, ?, 'ACTIVE', ?)",
                    (
                        grant_id,
                        owner_id,
                        _seal(data_key, "capability_grants", grant_id, capability_payload),
                    ),
                )
                _audit(staged, owner_id, data_key, "OWNER_CREATED", {
                    "display_name": display_name,
                })
                _outbox(staged, owner_id, data_key, "identity.user_created.v1", owner_id)
                _outbox(staged, owner_id, data_key, "consent.granted.v1", consent_id)
                staged.commit()
                verify_integrity(staged)
            finally:
                staged.close()
            write_bootstrap(
                setup_database,
                owner_id=owner_id,
                salt=salt,
                wrapped_key=wrapped_key,
                owner_confirmed=False,
                credential_kind=credential_kind,
                mfa_policy=mfa_policy,
            )
            os.replace(setup_database, db_path)
            os.replace(setup_bootstrap, bootstrap_path(db_path))
        return OwnerSetupResponse(
            owner_id=owner_id,
            totp_secret=totp_secret,
            totp_uri=pyotp.TOTP(totp_secret).provisioning_uri(
                name=display_name, issuer_name="LifeLedger"
            ),
            status="pending_mfa_confirmation",
        )

    @app.post("/api/v1/owner/setup/resume", tags=["Owner"])
    @serialized_database_state
    def resume_owner_setup(request: SetupResume) -> dict[str, str | bool]:
        try:
            unlocked = unlock_database_key(db_path, request.password)
        except DatabaseBootstrapError as exc:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "database_bootstrap_invalid"
            ) from exc
        if unlocked is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_credentials")
        bootstrap_owner_id, data_key = unlocked
        with transaction(db_path, data_key) as db:
            owner = _owner_row(db)
            if owner is None or owner["owner_id"] != bootstrap_owner_id:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "pending_setup_not_found")
            if _unlock_key(owner, request.password, data_key) is None:
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_credentials")
            if owner["confirmed"]:
                owner_salt = bytes(owner["kdf_salt"])
                owner_wrapped_key = bytes(owner["wrapped_key"])
                already_confirmed = True
                secret = ""
            else:
                owner_salt = bytes(owner["kdf_salt"])
                owner_wrapped_key = bytes(owner["wrapped_key"])
                already_confirmed = False
                secret = decrypt_bytes(
                    data_key,
                    owner["totp_ciphertext"],
                    f"owner-totp:{owner['owner_id']}".encode(),
                ).decode()
            if not already_confirmed:
                _audit(db, owner["owner_id"], data_key, "OWNER_SETUP_RESUMED", {})
        if already_confirmed:
            write_bootstrap(
                db_path,
                owner_id=bootstrap_owner_id,
                salt=owner_salt,
                wrapped_key=owner_wrapped_key,
                owner_confirmed=True,
                credential_kind=read_bootstrap_credential_kind(db_path),
                additional_password=read_additional_password_wrapper(db_path),
                mfa_policy=read_bootstrap_mfa_policy(db_path),
            )
        return {
            "totp_secret": secret,
            "totp_uri": pyotp.TOTP(secret).provisioning_uri(
                name="Owner", issuer_name="LifeLedger"
            ) if secret else "",
            "owner_confirmed": already_confirmed,
        }

    @app.post("/api/v1/owner/setup/passkey/challenge", tags=["Owner"])
    @serialized_database_state
    def setup_passkey_challenge(
        request: PasskeySetupChallengeRequest,
    ) -> dict[str, str]:
        try:
            unlocked = unlock_database_key(db_path, request.password)
            policy = read_bootstrap_mfa_policy(db_path)
        except DatabaseBootstrapError as exc:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "database_bootstrap_invalid"
            ) from exc
        if unlocked is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_credentials")
        if policy not in ("passkey", "passkey_totp_any", "passkey_totp"):
            raise HTTPException(status.HTTP_409_CONFLICT, "passkey_setup_not_selected")
        owner_id, data_key = unlocked
        with transaction(db_path, data_key) as connection:
            owner = _owner_row(connection)
            if owner is None or owner["owner_id"] != owner_id or owner["confirmed"]:
                raise HTTPException(status.HTTP_409_CONFLICT, "pending_setup_not_found")
        try:
            if request.recovery_key:
                credential, _, recovery_owner_id = open_portable_passkey_recovery_key(
                    request.recovery_key
                )
                if recovery_owner_id != owner_id:
                    raise ValueError("Passkey recovery key belongs to another owner.")
                challenge = passkey_ceremonies.issue(
                    owner_id, "reauthenticate",
                    AttestedCredentialData(credential.data).credential_id,
                )
            else:
                challenge = passkey_ceremonies.issue(
                    owner_id, "register", uuid.UUID(owner_id).bytes
                )
        except (RuntimeError, ValueError) as exc:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "passkey_challenge_failed") from exc
        return {
            "owner_id": owner_id,
            "challenge": b64encode(challenge),
            **({"credential_id": b64encode(
                AttestedCredentialData(credential.data).credential_id
            )} if request.recovery_key else {}),
        }

    @app.post(
        "/api/v1/owner/setup/passkey/confirm",
        response_model=SessionResponse,
        tags=["Owner"],
    )
    @serialized_database_state
    def confirm_passkey_setup(request: PasskeySetupConfirmation) -> SessionResponse:
        try:
            unlocked = unlock_database_key(db_path, request.password)
            policy = read_bootstrap_mfa_policy(db_path)
            challenge = b64decode(request.challenge)
        except (DatabaseBootstrapError, TypeError, ValueError) as exc:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "invalid_passkey_setup") from exc
        if unlocked is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_credentials")
        if policy not in ("passkey", "passkey_totp_any", "passkey_totp"):
            raise HTTPException(status.HTTP_409_CONFLICT, "passkey_setup_not_selected")
        owner_id, data_key = unlocked
        identity_created = False
        try:
            if request.recovery_key:
                recovered, recovered_label, recovery_owner_id = (
                    open_portable_passkey_recovery_key(request.recovery_key)
                )
                if recovery_owner_id != owner_id:
                    raise ValueError("Passkey recovery key belongs to another owner.")
                hardware_id = AttestedCredentialData(recovered.data).credential_id
                sign_count = passkey_ceremonies.authenticate(
                    request.response,
                    challenge=challenge,
                    owner_id=owner_id,
                    purpose="reauthenticate",
                    binding=hardware_id,
                    credential=recovered,
                )
                credential = PasskeyCredential(
                    recovered.data, sign_count, recovered.backup_eligible
                )
                passkey_label = request.passkey_label or recovered_label
            else:
                credential = passkey_ceremonies.register(
                    request.response,
                    challenge=challenge,
                    owner_id=owner_id,
                    binding=uuid.UUID(owner_id).bytes,
                )
                passkey_label = request.passkey_label
            with transaction(db_path, data_key) as connection:
                owner = _owner_row(connection)
                if owner is None or owner["owner_id"] != owner_id or owner["confirmed"]:
                    raise HTTPException(status.HTTP_409_CONFLICT, "pending_setup_not_found")
                if _unlock_key(owner, request.password, data_key) is None:
                    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_credentials")
                secret = decrypt_bytes(
                    data_key, owner["totp_ciphertext"], f"owner-totp:{owner_id}".encode()
                ).decode()
                step = None
                if policy in ("passkey_totp_any", "passkey_totp"):
                    if request.code is None:
                        raise HTTPException(status.HTTP_400_BAD_REQUEST, "totp_required")
                    step = _totp_step(secret, request.code, owner["last_totp_step"])
                    if step is None:
                        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_mfa_code")
                identity = IdentityStore(identity_path, owner_id)
                identity.create(secret, last_totp_step=step)
                identity.rename_totp(identity.totps()[0]["id"], request.totp_label)
                identity_created = True
                identity.install_passkey(
                    credential, policy, label=passkey_label
                )
                connection.execute(
                    "UPDATE identity_owner SET confirmed = 1, last_totp_step = ? "
                    "WHERE owner_id = ?", (step, owner_id),
                )
                connection.execute(
                    "INSERT OR REPLACE INTO metadata(key, value) VALUES (?, ?)",
                    (IDENTITY_POLICY_KEY, policy),
                )
                audit_recorded = _authentication_audit(
                    connection, owner_id, data_key, "OWNER_PASSKEY_CONFIRMED"
                )
                owner_salt = bytes(owner["kdf_salt"])
                owner_wrapped_key = bytes(owner["wrapped_key"])
        except HTTPException:
            if identity_created:
                identity_path.unlink(missing_ok=True)
                Path(f"{identity_path}.lock").unlink(missing_ok=True)
            raise
        except (OSError, RuntimeError, TypeError, ValueError, InvalidTag) as exc:
            if identity_created:
                identity_path.unlink(missing_ok=True)
                Path(f"{identity_path}.lock").unlink(missing_ok=True)
            raise HTTPException(
                status.HTTP_401_UNAUTHORIZED, "passkey_verification_failed"
            ) from exc
        write_bootstrap(
            db_path,
            owner_id=owner_id,
            salt=owner_salt,
            wrapped_key=owner_wrapped_key,
            owner_confirmed=True,
            credential_kind=read_bootstrap_credential_kind(db_path),
            mfa_policy=policy,
        )
        if not audit_recorded:
            _report_authentication_audit_failure("OWNER_PASSKEY_CONFIRMED")
        return SessionResponse(
            access_token=sessions.issue(owner_id, data_key),
            token_type="bearer",
            expires_in=int(SESSION_LIFETIME.total_seconds()),
            security_warning=None if audit_recorded else "authentication_audit_unavailable",
        )

    @app.post(
        "/api/v1/owner/setup/confirm",
        response_model=SessionResponse,
        tags=["Owner"],
    )
    @serialized_database_state
    def confirm_owner(request: TotpConfirmation) -> SessionResponse:
        if read_bootstrap_mfa_policy(db_path) != "totp":
            raise HTTPException(status.HTTP_409_CONFLICT, "passkey_confirmation_required")
        try:
            unlocked = unlock_database_key(db_path, request.password)
        except DatabaseBootstrapError as exc:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "database_bootstrap_invalid"
            ) from exc
        if unlocked is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_credentials")
        bootstrap_owner_id, data_key = unlocked
        with transaction(db_path, data_key) as connection:
            owner = _owner_row(connection)
            if (
                owner is None
                or owner["confirmed"]
                or owner["owner_id"] != bootstrap_owner_id
            ):
                raise HTTPException(status.HTTP_404_NOT_FOUND, "pending_setup_not_found")
            if _unlock_key(owner, request.password, data_key) is None:
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_credentials")
            secret = decrypt_bytes(
                data_key,
                owner["totp_ciphertext"],
                f"owner-totp:{owner['owner_id']}".encode(),
            ).decode()
            step = _totp_step(secret, request.code, owner["last_totp_step"])
            if step is None:
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_mfa_code")
            identity = IdentityStore(identity_path, owner["owner_id"])
            try:
                if not identity_path.exists():
                    try:
                        identity.create(
                            secret, last_totp_step=owner["last_totp_step"]
                        )
                        identity.rename_totp(
                            identity.totps()[0]["id"], request.totp_label
                        )
                    except FileExistsError:
                        pass
                if not identity.contains_totp_secret(secret):
                    raise HTTPException(
                        status.HTTP_409_CONFLICT, "identity_totp_mismatch"
                    )
                if not identity.verify_and_consume(request.code):
                    raise HTTPException(
                        status.HTTP_401_UNAUTHORIZED, "invalid_mfa_code"
                    )
            except HTTPException:
                raise
            except (OSError, RuntimeError, ValueError) as exc:
                raise HTTPException(
                    status.HTTP_503_SERVICE_UNAVAILABLE,
                    "windows_identity_store_unavailable",
                ) from exc
            connection.execute(
                "UPDATE identity_owner SET confirmed = 1, last_totp_step = ? "
                "WHERE owner_id = ?",
                (step, owner["owner_id"]),
            )
            audit_recorded = _authentication_audit(
                connection, owner["owner_id"], data_key, "OWNER_MFA_CONFIRMED"
            )
            owner_salt = bytes(owner["kdf_salt"])
            owner_wrapped_key = bytes(owner["wrapped_key"])
        write_bootstrap(
            db_path,
            owner_id=bootstrap_owner_id,
            salt=owner_salt,
            wrapped_key=owner_wrapped_key,
            owner_confirmed=True,
            credential_kind=read_bootstrap_credential_kind(db_path),
            mfa_policy=read_bootstrap_mfa_policy(db_path),
        )
        if not audit_recorded:
            _report_authentication_audit_failure("OWNER_MFA_CONFIRMED")
        return SessionResponse(
            access_token=sessions.issue(owner["owner_id"], data_key),
            token_type="bearer",
            expires_in=int(SESSION_LIFETIME.total_seconds()),
            security_warning=None if audit_recorded else "authentication_audit_unavailable",
        )

    @app.post("/api/v1/owner/unlock", response_model=SessionResponse, tags=["Owner"])
    @serialized_database_state
    def unlock_owner(request: UnlockRequest) -> SessionResponse:
        try:
            unlocked = unlock_database_key(db_path, request.password)
        except DatabaseBootstrapError as exc:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "database_bootstrap_invalid"
            ) from exc
        if unlocked is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_credentials")
        bootstrap_owner_id, data_key = unlocked
        identity = None
        if identity_path.exists():
            identity = IdentityStore(identity_path, bootstrap_owner_id)
            try:
                try:
                    identity.passkey_info()
                except IdentityStoreError:
                    pass
                else:
                    policy, _ = identity.passkey_info()
                    if policy != "passkey_totp_any":
                        raise HTTPException(
                            status.HTTP_409_CONFLICT, "passkey_authentication_required"
                        )
                    if not identity.verify_totp_for_any_policy(
                        request.code,
                        credential_id=request.totp_credential_id,
                    ):
                        raise HTTPException(
                            status.HTTP_401_UNAUTHORIZED, "invalid_mfa_code"
                        )
                    with transaction(db_path, data_key) as connection:
                        owner = _owner_row(connection)
                        if (
                            owner is None
                            or not owner["confirmed"]
                            or owner["owner_id"] != bootstrap_owner_id
                            or unlock_owner_credential(owner, request.password, data_key) is None
                        ):
                            raise HTTPException(
                                status.HTTP_401_UNAUTHORIZED, "invalid_credentials"
                            )
                        audit_recorded = _authentication_audit(
                            connection, bootstrap_owner_id, data_key, "OWNER_UNLOCKED"
                        )
                    if not audit_recorded:
                        _report_authentication_audit_failure("OWNER_UNLOCKED")
                    return SessionResponse(
                        access_token=sessions.issue(bootstrap_owner_id, data_key),
                        token_type="bearer",
                        expires_in=int(SESSION_LIFETIME.total_seconds()),
                        security_warning=(
                            None if audit_recorded else "authentication_audit_unavailable"
                        ),
                    )
                if not identity.verify_and_consume_totp(
                    request.code,
                    credential_id=request.totp_credential_id,
                ):
                    raise HTTPException(
                        status.HTTP_401_UNAUTHORIZED, "invalid_mfa_code"
                    )
            except HTTPException:
                raise
            except (OSError, RuntimeError, ValueError) as exc:
                raise HTTPException(
                    status.HTTP_503_SERVICE_UNAVAILABLE,
                    "windows_identity_store_unavailable",
                ) from exc
        with transaction(db_path, data_key) as connection:
            verify_integrity(connection)
            owner = _owner_row(connection)
            if (
                owner is None
                or not owner["confirmed"]
                or owner["owner_id"] != bootstrap_owner_id
            ):
                raise HTTPException(status.HTTP_409_CONFLICT, "owner_setup_required")
            policy = connection.execute(
                "SELECT value FROM metadata WHERE key = ?", (IDENTITY_POLICY_KEY,)
            ).fetchone()
            if policy is not None:
                raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "passkey_authentication_required")
            if unlock_owner_credential(owner, request.password, data_key) is None:
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_credentials")
            secret = decrypt_bytes(
                data_key,
                owner["totp_ciphertext"],
                f"owner-totp:{owner['owner_id']}".encode(),
            ).decode()
            step = (
                None if identity is not None
                else _totp_step(secret, request.code, owner["last_totp_step"])
            )
            if identity is None and step is None:
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_mfa_code")
            if step is not None:
                connection.execute(
                    "UPDATE identity_owner SET last_totp_step = ? WHERE owner_id = ?",
                    (step, owner["owner_id"]),
                )
            audit_recorded = _authentication_audit(
                connection, owner["owner_id"], data_key, "OWNER_UNLOCKED"
            )
        if not audit_recorded:
            _report_authentication_audit_failure("OWNER_UNLOCKED")
        return SessionResponse(
            access_token=sessions.issue(owner["owner_id"], data_key),
            token_type="bearer",
            expires_in=int(SESSION_LIFETIME.total_seconds()),
            security_warning=None if audit_recorded else "authentication_audit_unavailable",
        )

    @app.post("/api/v1/owner/lock", status_code=status.HTTP_204_NO_CONTENT, tags=["Owner"])
    def lock_owner(session: SessionDependency) -> Response:
        with transaction(db_path) as db:
            _check_session(db, session)
            _audit(db, session.owner_id, session.key, "OWNER_LOCKED", {})
        sessions.clear()
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @app.post(
        "/api/v1/patients",
        status_code=status.HTTP_201_CREATED,
        response_model=PatientDto,
        response_model_exclude_none=True,
        tags=["Patient"],
    )
    def create_patient(
        request: PatientCreate, session: SessionDependency
    ) -> dict[str, Any]:
        patient_id = str(uuid.uuid4())
        resource = _build_patient_resource(request, patient_id)
        with transaction(db_path) as connection:
            _authorize(connection, session, "Patient", "write")
            _record_resource(connection, session, "Patient", patient_id, None, resource)
            nostr_sync.record_local_change(
                connection, session, patient_id, "upsert", resource,
                database_path=db_path,
            )
        return _patient_dto(resource)

    @app.get(
        "/api/v1/patients",
        response_model=list[PatientDto],
        response_model_exclude_none=True,
        tags=["Patient"],
    )
    def list_patients(session: SessionDependency) -> list[dict[str, Any]]:
        with transaction(db_path) as connection:
            _authorize(connection, session, "Patient", "read")
            rows = connection.execute(
                "SELECT resource_id, payload FROM patients WHERE owner_id = ? ORDER BY created_at",
                (session.owner_id,),
            ).fetchall()
            for row in rows:
                _audit(connection, session.owner_id, session.key, "FHIR_READ", {
                    "resource_type": "Patient",
                    "resource_id": row["resource_id"],
                })
            return [
                _patient_dto(_open_resource(
                    session.key, "patients", row["resource_id"], row["payload"]
                ))
                for row in rows
            ]

    @app.get(
        "/api/v1/patients/{patient_id}",
        response_model=PatientDto,
        response_model_exclude_none=True,
        tags=["Patient"],
    )
    def get_patient(patient_id: str, session: SessionDependency) -> dict[str, Any]:
        with transaction(db_path) as connection:
            _authorize(connection, session, "Patient", "read")
            row = connection.execute(
                "SELECT payload FROM patients WHERE owner_id = ? AND resource_id = ?",
                (session.owner_id, patient_id),
            ).fetchone()
            if row is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "patient_not_found")
            resource = _open_resource(session.key, "patients", patient_id, row["payload"])
            _audit(connection, session.owner_id, session.key, "FHIR_READ", {
                "resource_type": "Patient",
                "resource_id": patient_id,
            })
        return _patient_dto(resource)

    @app.put(
        "/api/v1/patients/{patient_id}",
        response_model=PatientDto,
        response_model_exclude_none=True,
        tags=["Patient"],
    )
    def update_patient(
        patient_id: str, request: PatientReplace, session: SessionDependency
    ) -> dict[str, Any]:
        if request.id is not None and request.id != patient_id:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "patient_id_mismatch")
        resource = _build_patient_resource(request, patient_id)
        with transaction(db_path) as connection:
            _authorize(connection, session, "Patient", "write")
            row = connection.execute(
                "SELECT payload FROM patients WHERE owner_id = ? AND resource_id = ?",
                (session.owner_id, patient_id),
            ).fetchone()
            if row is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "patient_not_found")
            existing = _open_resource(session.key, "patients", patient_id, row["payload"])
            resource["active"] = existing.get("active", True)
            connection.execute(
                "UPDATE patients SET payload = ? WHERE owner_id = ? AND resource_id = ?",
                (
                    _seal_resource(session.key, "patients", patient_id, resource),
                    session.owner_id,
                    patient_id,
                ),
            )
            _audit(connection, session.owner_id, session.key, "FHIR_UPDATED", {
                "resource_type": "Patient",
                "resource_id": patient_id,
            })
            _outbox(connection, session.owner_id, session.key, "fhir.updated.v1", patient_id)
            if resource != existing:
                nostr_sync.record_local_change(
                    connection, session, patient_id, "upsert", resource,
                    database_path=db_path,
                )
        return _patient_dto(resource)

    @app.delete(
        "/api/v1/patients/{patient_id}",
        status_code=status.HTTP_204_NO_CONTENT,
        tags=["Patient"],
    )
    def delete_patient(patient_id: str, session: SessionDependency) -> Response:
        with transaction(db_path) as connection:
            _authorize(connection, session, "Patient", "write")
            row = connection.execute(
                "SELECT payload FROM patients WHERE owner_id = ? AND resource_id = ?",
                (session.owner_id, patient_id),
            ).fetchone()
            if row is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "patient_not_found")
            resource = _open_resource(session.key, "patients", patient_id, row["payload"])
            if resource.get("active") is not False:
                resource["active"] = False
                connection.execute(
                    "UPDATE patients SET payload = ? WHERE owner_id = ? AND resource_id = ?",
                    (
                        _seal_resource(session.key, "patients", patient_id, resource),
                        session.owner_id,
                        patient_id,
                    ),
                )
                _audit(connection, session.owner_id, session.key, "FHIR_DELETED", {
                    "resource_type": "Patient",
                    "resource_id": patient_id,
                })
                _outbox(connection, session.owner_id, session.key, "fhir.deleted.v1", patient_id)
                nostr_sync.record_local_change(
                    connection, session, patient_id, "tombstone", None,
                    database_path=db_path,
                )
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @app.post(
        "/api/v1/coverages",
        status_code=status.HTTP_201_CREATED,
        response_model=FhirCoverage,
        response_model_exclude_none=True,
        tags=["Coverage"],
    )
    def create_coverage(
        request: CoverageCreate, session: SessionDependency
    ) -> dict[str, Any]:
        resource = request.resource.model_dump(exclude_none=True, by_alias=True)
        coverage_id = str(uuid.uuid4())
        patient_id = _validate_coverage(resource, coverage_id)
        with transaction(db_path) as connection:
            _authorize(connection, session, "Coverage", "write")
            created_at = _record_resource(
                connection, session, "Coverage", coverage_id, patient_id, resource
            )
            nostr_sync.record_fhir_resource_change(
                connection, session, "Coverage", coverage_id, patient_id,
                resource, created_at, database_path=db_path,
            )
        return resource

    @app.get(
        "/api/v1/patients/{patient_id}/coverage-dates",
        response_model=list[CoverageDates],
        tags=["Coverage"],
    )
    def coverage_dates(patient_id: str, session: SessionDependency) -> list[dict[str, Any]]:
        with transaction(db_path) as connection:
            _authorize(connection, session, "Coverage", "read")
            rows = connection.execute(
                "SELECT resource_id, created_at, payload FROM coverages "
                "WHERE owner_id = ? AND patient_id = ? ORDER BY created_at",
                (session.owner_id, patient_id),
            ).fetchall()
            result = {
                row["resource_id"]: {
                    "id": row["resource_id"],
                    "created_at": row["created_at"],
                    "cancelled_at": None,
                }
                for row in rows
            }
            unresolved = {
                row["resource_id"] for row in rows
                if _open_resource(session.key, "coverages", row["resource_id"], row["payload"])["status"] == "cancelled"
            }
            if unresolved:
                events = connection.execute(
                    "SELECT event_id, event_type, occurred_at, payload FROM audit "
                    "WHERE owner_id = ? AND event_type IN ('FHIR_CREATED', 'FHIR_UPDATED', 'FHIR_DELETED') "
                    "ORDER BY rowid DESC",
                    (session.owner_id,),
                )
                for event in events:
                    details = _open(session.key, "audit", event["event_id"], event["payload"])
                    resource_id = details.get("resource_id")
                    if details.get("resource_type") != "Coverage" or resource_id not in unresolved:
                        continue
                    if event["event_type"] == "FHIR_UPDATED":
                        before = details.get("coverage_status_before")
                        after = details.get("coverage_status_after")
                        if before == after == "cancelled":
                            continue
                        if before is not None and after == "cancelled":
                            result[resource_id]["cancelled_at"] = event["occurred_at"]
                    elif event["event_type"] == "FHIR_DELETED" or details.get("coverage_status") == "cancelled":
                        result[resource_id]["cancelled_at"] = event["occurred_at"]
                    unresolved.remove(resource_id)
                    if not unresolved:
                        break
            for resource_id in result:
                _audit(connection, session.owner_id, session.key, "FHIR_READ", {
                    "resource_type": "Coverage",
                    "resource_id": resource_id,
                })
            return list(result.values())

    @app.get(
        "/api/v1/coverages",
        response_model=list[FhirCoverage],
        response_model_exclude_none=True,
        tags=["Coverage"],
    )
    def list_coverages(
        session: SessionDependency, beneficiary_id: str | None = None
    ) -> list[dict[str, Any]]:
        with transaction(db_path) as connection:
            _authorize(connection, session, "Coverage", "read")
            if beneficiary_id is None:
                rows = connection.execute(
                    "SELECT resource_id, payload FROM coverages "
                    "WHERE owner_id = ? ORDER BY created_at",
                    (session.owner_id,),
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT resource_id, payload FROM coverages "
                    "WHERE owner_id = ? AND patient_id = ? ORDER BY created_at",
                    (session.owner_id, beneficiary_id),
                ).fetchall()
            result = []
            for row in rows:
                result.append(_open_resource(
                    session.key, "coverages", row["resource_id"], row["payload"]
                ))
                _audit(connection, session.owner_id, session.key, "FHIR_READ", {
                    "resource_type": "Coverage",
                    "resource_id": row["resource_id"],
                })
            return result

    @app.get(
        "/api/v1/coverages/{coverage_id}",
        response_model=FhirCoverage,
        response_model_exclude_none=True,
        tags=["Coverage"],
    )
    def get_coverage(coverage_id: str, session: SessionDependency) -> dict[str, Any]:
        with transaction(db_path) as connection:
            _authorize(connection, session, "Coverage", "read")
            row = connection.execute(
                "SELECT created_at, payload FROM coverages "
                "WHERE owner_id = ? AND resource_id = ?",
                (session.owner_id, coverage_id),
            ).fetchone()
            if row is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "coverage_not_found")
            resource = _open_resource(session.key, "coverages", coverage_id, row["payload"])
            _audit(connection, session.owner_id, session.key, "FHIR_READ", {
                "resource_type": "Coverage",
                "resource_id": coverage_id,
            })
            return resource

    @app.put(
        "/api/v1/coverages/{coverage_id}",
        response_model=FhirCoverage,
        response_model_exclude_none=True,
        tags=["Coverage"],
    )
    def update_coverage(
        coverage_id: str, request: CoverageCreate, session: SessionDependency
    ) -> dict[str, Any]:
        resource = request.resource.model_dump(exclude_none=True, by_alias=True)
        if resource.get("id") not in {None, coverage_id}:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "coverage_id_mismatch")
        patient_id = _validate_coverage(resource, coverage_id)
        with transaction(db_path) as connection:
            _authorize(connection, session, "Coverage", "write")
            existing = connection.execute(
                "SELECT payload FROM coverages WHERE owner_id = ? AND resource_id = ?",
                (session.owner_id, coverage_id),
            ).fetchone()
            if existing is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "coverage_not_found")
            previous = _open_resource(session.key, "coverages", coverage_id, existing["payload"])
            patient = connection.execute(
                "SELECT 1 FROM patients WHERE owner_id = ? AND resource_id = ?",
                (session.owner_id, patient_id),
            ).fetchone()
            if patient is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "patient_not_found")
            connection.execute(
                "UPDATE coverages SET patient_id = ?, payload = ? "
                "WHERE owner_id = ? AND resource_id = ?",
                (
                    patient_id,
                    _seal_resource(session.key, "coverages", coverage_id, resource),
                    session.owner_id,
                    coverage_id,
                ),
            )
            _audit(connection, session.owner_id, session.key, "FHIR_UPDATED", {
                "resource_type": "Coverage",
                "resource_id": coverage_id,
                "coverage_status_before": previous["status"],
                "coverage_status_after": resource["status"],
            })
            _outbox(connection, session.owner_id, session.key, "fhir.updated.v1", coverage_id)
            row_created = connection.execute(
                "SELECT created_at FROM coverages "
                "WHERE owner_id = ? AND resource_id = ?",
                (session.owner_id, coverage_id),
            ).fetchone()["created_at"]
            nostr_sync.record_fhir_resource_change(
                connection, session, "Coverage", coverage_id, patient_id,
                resource, row_created, database_path=db_path,
            )
        return resource

    @app.delete(
        "/api/v1/coverages/{coverage_id}",
        status_code=status.HTTP_204_NO_CONTENT,
        tags=["Coverage"],
    )
    def delete_coverage(coverage_id: str, session: SessionDependency) -> Response:
        with transaction(db_path) as connection:
            _authorize(connection, session, "Coverage", "write")
            row = connection.execute(
                "SELECT created_at, payload FROM coverages "
                "WHERE owner_id = ? AND resource_id = ?",
                (session.owner_id, coverage_id),
            ).fetchone()
            if row is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "coverage_not_found")
            resource = _open_resource(session.key, "coverages", coverage_id, row["payload"])
            if resource["status"] != "cancelled":
                resource["status"] = "cancelled"
                connection.execute(
                    "UPDATE coverages SET payload = ? WHERE owner_id = ? AND resource_id = ?",
                    (
                        _seal_resource(session.key, "coverages", coverage_id, resource),
                        session.owner_id,
                        coverage_id,
                    ),
                )
                _audit(connection, session.owner_id, session.key, "FHIR_DELETED", {
                    "resource_type": "Coverage",
                    "resource_id": coverage_id,
                })
                _outbox(connection, session.owner_id, session.key, "fhir.deleted.v1", coverage_id)
                nostr_sync.record_fhir_resource_change(
                    connection, session, "Coverage", coverage_id,
                    resource["beneficiary"]["reference"].removeprefix("Patient/"),
                    resource, row["created_at"],
                    operation="tombstone", database_path=db_path,
                )
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @app.post(
        "/api/v1/patients/{patient_id}/documents",
        status_code=status.HTTP_201_CREATED,
        response_model=DocumentReferenceResource,
        tags=["DocumentReference"],
    )
    def import_document(
        patient_id: str, request: DocumentCreate, session: SessionDependency
    ) -> dict[str, Any]:
        if request.patient_id != patient_id:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "patient_id_mismatch")
        try:
            content = b64decode(request.content_base64)
        except ValueError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid_base64") from exc
        if not content or len(content) > MAX_BLOB_DOCUMENT_BYTES:
            raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "document_size_out_of_range")
        if request.content_type == "application/pdf" and not content.startswith(b"%PDF-"):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "document_type_mismatch")
        if request.content_type == "image/png" and not content.startswith(b"\x89PNG\r\n\x1a\n"):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "document_type_mismatch")
        if request.content_type == "text/plain":
            try:
                content.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "document_type_mismatch") from exc
        document_id = str(uuid.uuid4())
        now = utc_now()
        resource = {
            "resourceType": "DocumentReference",
            "id": document_id,
            "status": "current",
            "subject": {"reference": f"Patient/{patient_id}"},
            "date": now,
            "content": [{
                "attachment": {
                    "contentType": request.content_type,
                    "title": document_title_for_content_type(
                        request.title, request.content_type
                    ),
                    "size": len(content),
                    "hash": b64encode(hashlib.sha256(content).digest()),
                    "data": b64encode(content),
                }
            }],
            "extension": [{"url": "urn:lifeledger:synthetic-data", "valueBoolean": True}],
        }
        with transaction(db_path) as connection:
            _authorize(connection, session, "DocumentReference", "write")
            stored = store_document_blob(resource, session.key)
            _record_resource(
                connection, session, "DocumentReference", document_id, patient_id, stored
            )
            nostr_sync.record_document_change(
                connection, session, stored, patient_id, blobs_dir,
                database_path=db_path,
            )
        return stored

    @app.get(
        "/api/v1/patients/{patient_id}/documents",
        response_model=list[DocumentReferenceResource],
        tags=["DocumentReference"],
    )
    def list_documents(patient_id: str, session: SessionDependency) -> list[dict[str, Any]]:
        with transaction(db_path) as connection:
            _authorize(connection, session, "DocumentReference", "read")
            rows = connection.execute(
                "SELECT resource_id, payload FROM document_references "
                "WHERE owner_id = ? AND patient_id = ? ORDER BY created_at",
                (session.owner_id, patient_id),
            ).fetchall()
            for row in rows:
                _audit(connection, session.owner_id, session.key, "FHIR_READ", {
                    "resource_type": "DocumentReference",
                    "resource_id": row["resource_id"],
                })
            return [
                _open_resource(session.key, "document_references", row["resource_id"], row["payload"])
                for row in rows
            ]

    @app.get("/api/v1/documents/{document_id}", response_model=DocumentReferenceResource, tags=["DocumentReference"])
    def get_document(document_id: str, session: SessionDependency) -> dict[str, Any]:
        with transaction(db_path) as connection:
            _authorize(connection, session, "DocumentReference", "read")
            row = connection.execute(
                "SELECT payload FROM document_references WHERE owner_id = ? AND resource_id = ?",
                (session.owner_id, document_id),
            ).fetchone()
            if row is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "document_not_found")
            resource = _open_resource(session.key, "document_references", document_id, row["payload"])
            result = load_document_blob(resource, session.key)
            _audit(connection, session.owner_id, session.key, "FHIR_READ", {
                "resource_type": "DocumentReference", "resource_id": document_id,
            })
            return result

    @app.delete(
        "/api/v1/documents/{document_id}",
        status_code=status.HTTP_204_NO_CONTENT,
        tags=["DocumentReference"],
    )
    def delete_document(document_id: str, session: SessionDependency) -> Response:
        with transaction(db_path) as connection:
            _authorize(connection, session, "DocumentReference", "write")
            row = connection.execute(
                "SELECT payload FROM document_references "
                "WHERE owner_id = ? AND resource_id = ?",
                (session.owner_id, document_id),
            ).fetchone()
            if row is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "document_not_found")
            resource = _open_resource(
                session.key, "document_references", document_id, row["payload"]
            )
            if resource["status"] != "entered-in-error":
                resource["status"] = "entered-in-error"
                connection.execute(
                    "UPDATE document_references SET payload = ? "
                    "WHERE owner_id = ? AND resource_id = ?",
                    (
                        _seal_resource(
                            session.key, "document_references", document_id, resource
                        ),
                        session.owner_id,
                        document_id,
                    ),
                )
                _audit(connection, session.owner_id, session.key, "FHIR_DELETED", {
                    "resource_type": "DocumentReference",
                    "resource_id": document_id,
                })
                _outbox(connection, session.owner_id, session.key, "fhir.deleted.v1", document_id)
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @app.post(
        "/api/v1/patients/{patient_id}/medication-statements",
        status_code=status.HTTP_201_CREATED,
        response_model=MedicationStatementResource,
        tags=["MedicationStatement"],
    )
    def create_medication(
        patient_id: str, request: MedicationCreate, session: SessionDependency
    ) -> dict[str, Any]:
        if request.patient_id != patient_id:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "patient_id_mismatch")
        if request.effective_datetime.tzinfo is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "timezone_required")
        medication_id = str(uuid.uuid4())
        effective = request.effective_datetime.astimezone(timezone.utc).isoformat()
        resource = {
            "resourceType": "MedicationStatement",
            "id": medication_id,
            "status": request.status,
            "medicationCodeableConcept": {"text": request.medication_text},
            "subject": {"reference": f"Patient/{patient_id}"},
            "effectiveDateTime": effective,
            "dateAsserted": utc_now(),
            "extension": [{"url": "urn:lifeledger:synthetic-data", "valueBoolean": True}],
        }
        with transaction(db_path) as connection:
            _authorize(connection, session, "MedicationStatement", "write")
            created_at = _record_resource(
                connection,
                session,
                "MedicationStatement",
                medication_id,
                patient_id,
                resource,
            )
            nostr_sync.record_fhir_resource_change(
                connection, session, "MedicationStatement", medication_id, patient_id,
                resource, created_at, database_path=db_path,
            )
        return resource

    @app.get(
        "/api/v1/patients/{patient_id}/medication-statements",
        response_model=list[MedicationStatementResource],
        tags=["MedicationStatement"],
    )
    def list_medications(patient_id: str, session: SessionDependency) -> list[dict[str, Any]]:
        with transaction(db_path) as connection:
            _authorize(connection, session, "MedicationStatement", "read")
            rows = connection.execute(
                "SELECT resource_id, payload FROM medication_statements "
                "WHERE owner_id = ? AND patient_id = ? ORDER BY created_at",
                (session.owner_id, patient_id),
            ).fetchall()
            for row in rows:
                _audit(connection, session.owner_id, session.key, "FHIR_READ", {
                    "resource_type": "MedicationStatement",
                    "resource_id": row["resource_id"],
                })
            return [
            _open_resource(session.key, "medication_statements", row["resource_id"], row["payload"])
                for row in rows
            ]

    @app.post(
        "/api/v1/import/fhir/preview",
        response_model=FhirImportPreviewResponse,
        tags=["Import"],
    )
    def preview_fhir_import(
        request: FhirImportPreviewRequest, session: SessionDependency
    ) -> dict[str, Any]:
        try:
            resources, source, unsupported_count = parse_document(request.content)
            normalized_resources = []
            warnings: list[str] = []
            for index, resource in enumerate(resources):
                if resource.get("resourceType") not in {
                    "Patient", "Coverage", "MedicationStatement", "DocumentReference"
                }:
                    warnings.append(
                        f"Unsupported resource type {resource.get('resourceType', 'unknown')} was skipped."
                    )
                    continue
                resource_type, normalized, original_id, resource_warnings = normalize_resource(resource)
                normalized_resources.append({
                    "key": f"resource-{index}",
                    "resource_type": resource_type,
                    "original_id": original_id,
                    "reference_id": resource.get("__import_reference_id") or original_id,
                    "resource": normalized,
                    "warnings": resource_warnings,
                })
                warnings.extend(resource_warnings)
            for index, item in enumerate(normalized_resources):
                duplicate = any(
                    previous["resource_type"] == item["resource_type"]
                    and _import_identity_matches(
                        item["resource_type"],
                        previous["resource"],
                        item["resource"],
                        item["original_id"],
                    )
                    for previous in normalized_resources[:index]
                )
                if duplicate:
                    if item["resource_type"] == "DocumentReference":
                        item["deduplicate"] = True
                    elif item["resource_type"] == "Coverage":
                        warning = (
                            "Multiple Coverage resources in this file share an identifier; "
                            "they remain separate records."
                        )
                        item["warnings"].append(warning)
                        warnings.append(warning)
                    else:
                        raise ImportProblem(
                            "duplicate_import_resource",
                            "FHIR import contains duplicate non-document resource identities.",
                        )
        except ImportProblem as exc:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, exc.code) from exc

        supported_types = {item["resource_type"] for item in normalized_resources}
        lookup_types = supported_types | (
            {"Patient"}
            if supported_types & {"Coverage", "MedicationStatement", "DocumentReference"}
            else set()
        )
        with transaction(db_path) as connection:
            for resource_type in lookup_types:
                _authorize(connection, session, resource_type, "read")
            for resource_type in supported_types:
                _authorize(connection, session, resource_type, "write")
            existing: dict[str, list[tuple[str, dict[str, Any]]]] = {}
            for resource_type in lookup_types:
                table, _ = TABLES[resource_type]
                rows = connection.execute(
                    f'SELECT resource_id, payload FROM "{table}" WHERE owner_id = ?',
                    (session.owner_id,),
                ).fetchall()
                existing[resource_type] = [
                    (
                        row["resource_id"],
                        _open_resource(session.key, table, row["resource_id"], row["payload"]),
                    )
                    for row in rows
                ]
            _audit(connection, session.owner_id, session.key, "FHIR_IMPORT_PREVIEW", {
                "source": source,
                "resource_count": len(resources),
                "supported_count": len(normalized_resources),
                "unsupported_count": unsupported_count,
                "warning_count": len(warnings),
            })

        by_original_patient_id = {
            item["reference_id"]: item for item in normalized_resources
            if item["resource_type"] == "Patient" and item["reference_id"]
        }
        local_patient_ids = {resource_id for resource_id, _ in existing.get("Patient", [])}
        for item in normalized_resources:
            resource = item["resource"]
            reference = (
                resource.get("beneficiary", {}).get("reference")
                if item["resource_type"] == "Coverage"
                else resource.get("subject", {}).get("reference")
                if item["resource_type"] in {"MedicationStatement", "DocumentReference"}
                else None
            )
            match = re.fullmatch(r"Patient/([A-Za-z0-9.-]{1,64})", reference or "")
            if match and match.group(1) not in by_original_patient_id and match.group(1) not in local_patient_ids:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "missing_patient")
            item["patient_reference"] = match.group(1) if match else None

        candidates = []
        imported_field_count = 0
        existing_by_type = existing
        for item in normalized_resources:
            resource_type = item["resource_type"]
            resource = item["resource"]
            if resource_type == "Patient":
                matches = [
                    (resource_id, current, "name_and_birth_date")
                    for resource_id, current in existing_by_type.get("Patient", [])
                    if _patient_dto(current)["current_name"].casefold()
                    == _patient_dto(resource)["current_name"].casefold()
                    and current.get("birthDate") == resource.get("birthDate")
                ]
            elif resource_type == "Coverage":
                identity = {
                    (value.get("system"), value.get("value"))
                    for value in resource.get("identifier", [])
                    if isinstance(value, dict)
                }
                matches = [
                    (resource_id, current, "coverage_identifier")
                    for resource_id, current in existing_by_type.get("Coverage", [])
                    if identity.intersection({
                        (value.get("system"), value.get("value"))
                        for value in current.get("identifier", [])
                        if isinstance(value, dict)
                    })
                ]
            elif resource_type == "MedicationStatement":
                identifiers = resource.get("identifier", [])
                matches = [
                    (resource_id, current, "resource_id")
                    for resource_id, current in existing_by_type.get("MedicationStatement", [])
                    if item["original_id"] and item["original_id"] == current.get("id")
                ]
                if not matches and identifiers:
                    identity = {
                        (value.get("system"), value.get("value"))
                        for value in identifiers if isinstance(value, dict)
                    }
                    matches = [
                        (resource_id, current, "identifier")
                        for resource_id, current in existing_by_type.get("MedicationStatement", [])
                        if identity.intersection({
                            (value.get("system"), value.get("value"))
                            for value in current.get("identifier", [])
                            if isinstance(value, dict)
                        })
                    ]
            else:
                attachment = resource["content"][0]["attachment"]
                matches = [
                    (resource_id, current, "attachment_hash")
                    for resource_id, current in existing_by_type.get("DocumentReference", [])
                    if (
                        item["original_id"] and item["original_id"] == current.get("id")
                    ) or (
                        attachment.get("hash")
                        and current.get("content", [{}])[0].get("attachment", {}).get("hash")
                        == attachment["hash"]
                    )
                ]
            match_data = []
            for resource_id, current, reason in matches:
                if resource_type == "Patient":
                    label = _patient_dto(current)["current_name"]
                elif resource_type == "Coverage":
                    payors = current.get("payor", [])
                    display = payors[0].get("display", "Coverage") if payors else "Coverage"
                    label = f"{display} — {current.get('status', '')} — {resource_id}"
                else:
                    label = resource_id
                match_data.append({
                    "id": resource_id,
                    "label": label,
                    "reason": reason,
                    "field_options": _import_field_options(current, resource),
                })
                imported_field_count += len(_import_field_values(resource))
            if matches and resource_type == "DocumentReference" and any(reason == "attachment_hash" for _, _, reason in matches):
                item["deduplicate"] = True
            item["matches"] = match_data
            candidates.append({
                **{key: item[key] for key in ("key", "resource_type", "original_id", "patient_reference", "warnings")},
                "display": (
                    _patient_dto(resource)["current_name"]
                    if resource_type == "Patient"
                    else resource.get("payor", [{}])[0].get("display", resource_type)
                    if resource_type == "Coverage"
                    else resource.get("medicationCodeableConcept", {}).get("text", resource_type)
                    if resource_type == "MedicationStatement"
                    else resource.get("content", [{}])[0].get("attachment", {}).get("title", resource_type)
                ),
                "matches": match_data,
                "deduplicate": bool(item.get("deduplicate")),
                "field_count": len(_import_field_values(resource)),
            })

        preview_id = str(uuid.uuid4())
        with import_previews_lock:
            now = time.monotonic()
            for key, value in list(import_previews.items()):
                if value["expires_at"] <= now or value["owner_id"] == session.owner_id:
                    del import_previews[key]
            if len(import_previews) >= 4:
                oldest = min(import_previews, key=lambda key: import_previews[key]["expires_at"])
                del import_previews[oldest]
            matched_ids = {
                item["resource_type"]: {
                    match["id"] for candidate in normalized_resources
                    if candidate["resource_type"] == item["resource_type"]
                    for match in candidate.get("matches", [])
                }
                for item in normalized_resources
            }
            existing_snapshot = {
                resource_type: [
                    (resource_id, resource)
                    for resource_id, resource in records
                    if resource_id in matched_ids.get(resource_type, set())
                ]
                for resource_type, records in existing.items()
            }
            import_previews[preview_id] = {
                "owner_id": session.owner_id,
                "content_hash": import_source_hash(request.content),
                "source": source,
                "resources": normalized_resources,
                "existing": existing_snapshot,
                "expires_at": now + 600,
                "warnings": warnings,
                "unsupported_count": unsupported_count,
            }
        return {
            "preview_id": preview_id,
            "source": source,
            "resource_count": len(resources),
            "supported_count": len(normalized_resources),
            "unsupported_count": unsupported_count,
            "field_count": sum(item["field_count"] for item in candidates),
            "warning_count": len(warnings),
            "warnings": warnings,
            "resources": candidates,
        }

    @app.post(
        "/api/v1/import/fhir/commit",
        response_model=FhirImportSummary,
        tags=["Import"],
    )
    def commit_fhir_import(
        request: FhirImportCommitRequest, session: SessionDependency
    ) -> dict[str, Any]:
        with import_previews_lock:
            preview = import_previews.get(request.preview_id)
            if (
                preview is not None
                and preview["expires_at"] > time.monotonic()
                and preview["owner_id"] == session.owner_id
            ):
                import_previews.pop(request.preview_id)
            else:
                preview = None
        if preview is None:
            raise HTTPException(status.HTTP_409_CONFLICT, "import_preview_expired")
        planned = {item["key"]: item for item in preview["resources"]}
        decisions = {item.candidate_key: item for item in request.decisions}
        if len(decisions) != len(request.decisions) or set(decisions) != set(planned):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "import_decisions_incomplete")
        imported_at = utc_now()
        import_id = str(uuid.uuid4())
        summary = {
            "import_id": import_id,
            "source": preview["source"],
            "resource_count": 0,
            "field_count": 0,
            "unsupported_count": preview["unsupported_count"],
            "warning_count": len(preview["warnings"]),
            "warnings": preview["warnings"],
        }
        patient_id_map: dict[str, str] = {}
        decisions_list = sorted(
            preview["resources"],
            key=lambda item: (item["resource_type"] != "Patient", item["key"]),
        )
        with transaction(db_path) as connection:
            for item in decisions_list:
                decision = decisions[item["key"]]
                if item.get("deduplicate") and decision.action != "skip":
                    raise HTTPException(status.HTTP_400_BAD_REQUEST, "duplicate_document_must_be_skipped")
                if decision.action == "skip":
                    continue
                if decision.action == "merge":
                    match = next(
                        (candidate for candidate in item.get("matches", []) if candidate["id"] == decision.target_id),
                        None,
                    )
                    if match is None:
                        raise HTTPException(status.HTTP_400_BAD_REQUEST, "import_match_not_allowed")
                    if not set(decision.fields).issubset({field["path"] for field in match["field_options"]}):
                        raise HTTPException(status.HTTP_400_BAD_REQUEST, "import_field_not_allowed")
                elif decision.target_id or decision.fields:
                    raise HTTPException(status.HTTP_400_BAD_REQUEST, "invalid_new_resource_decision")
                # All write grants are checked again at commit; authorization
                # is never inferred from the preview response.
                _authorize(connection, session, item["resource_type"], "write")

            for item in decisions_list:
                if decisions[item["key"]].action != "new":
                    continue
                resource_type = item["resource_type"]
                table, _ = TABLES[resource_type]
                rows = connection.execute(
                    f'SELECT resource_id, payload FROM "{table}" WHERE owner_id = ?',
                    (session.owner_id,),
                ).fetchall()
                current_matches = {
                    row["resource_id"]: current
                    for row in rows
                    for current in [
                        _open_resource(session.key, table, row["resource_id"], row["payload"])
                    ]
                    if _import_identity_matches(
                        resource_type,
                        current,
                        item["resource"],
                        item["original_id"],
                    )
                }
                preview_match_ids = {match["id"] for match in item["matches"]}
                snapshots = dict(preview["existing"].get(resource_type, []))
                if (
                    set(current_matches) != preview_match_ids
                    or any(current != snapshots.get(resource_id) for resource_id, current in current_matches.items())
                ):
                    raise HTTPException(status.HTTP_409_CONFLICT, "import_target_changed")

            for item in decisions_list:
                decision = decisions[item["key"]]
                if item["resource_type"] != "Patient" or decision.action == "skip":
                    continue
                resource = item["resource"]
                if decision.action == "new":
                    resource_id = str(uuid.uuid4())
                    resource["id"] = resource_id
                    _record_resource(
                        connection, session, "Patient", resource_id, None, resource,
                        {
                            "source": preview["source"],
                            "original_id": item["original_id"],
                            "imported_at": imported_at,
                            "import_id": import_id,
                        },
                    )
                    summary["resource_count"] += 1
                    summary["field_count"] += len(_import_field_values(resource))
                else:
                    resource_id = decision.target_id
                    match_info = next(
                        (match for match in item.get("matches", []) if match["id"] == resource_id),
                        None,
                    )
                    if not match_info:
                        raise HTTPException(status.HTTP_400_BAD_REQUEST, "import_match_not_allowed")
                    row = connection.execute(
                        "SELECT payload FROM patients WHERE owner_id = ? AND resource_id = ?",
                        (session.owner_id, resource_id),
                    ).fetchone()
                    if row is None:
                        raise HTTPException(status.HTTP_409_CONFLICT, "import_target_changed")
                    existing = _open_resource(session.key, "patients", resource_id, row["payload"])
                    expected = next(
                        (old for old_id, old in preview["existing"].get("Patient", []) if old_id == resource_id),
                        None,
                    )
                    if expected is None or import_source_hash(json.dumps(existing, sort_keys=True)) != import_source_hash(json.dumps(expected, sort_keys=True)):
                        raise HTTPException(status.HTTP_409_CONFLICT, "import_target_changed")
                    allowed_fields = {field["path"] for field in match_info["field_options"]}
                    if not set(decision.fields).issubset(allowed_fields):
                        raise HTTPException(status.HTTP_400_BAD_REQUEST, "import_field_not_allowed")
                    resource = _merge_import_fields(existing, resource, set(decision.fields))
                    resource["id"] = resource_id
                    prior = _open(session.key, "patients", resource_id, row["payload"]).get("provenance")
                    connection.execute(
                        "UPDATE patients SET payload = ? WHERE owner_id = ? AND resource_id = ?",
                        (
                            _seal_resource(session.key, "patients", resource_id, resource, {
                                "source": preview["source"],
                                "original_id": item["original_id"],
                                "imported_at": imported_at,
                                "import_id": import_id,
                                "previous": prior,
                            }),
                            session.owner_id,
                            resource_id,
                        ),
                    )
                    _audit(connection, session.owner_id, session.key, "FHIR_UPDATED", {
                        "resource_type": "Patient", "resource_id": resource_id, "source": preview["source"],
                    })
                    _outbox(connection, session.owner_id, session.key, "fhir.updated.v1", resource_id)
                    summary["resource_count"] += 1
                    summary["field_count"] += len(decision.fields)
                if item["original_id"]:
                    patient_id_map[item["original_id"]] = resource_id
                if item["reference_id"]:
                    patient_id_map[item["reference_id"]] = resource_id

            for item in decisions_list:
                if item["resource_type"] == "Patient":
                    continue
                decision = decisions[item["key"]]
                if decision.action == "skip":
                    continue
                resource_type = item["resource_type"]
                resource = json.loads(json.dumps(item["resource"]))
                patient_reference = item["patient_reference"]
                patient_id = patient_id_map.get(patient_reference or "", patient_reference)
                if patient_id:
                    patient_exists = connection.execute(
                        "SELECT 1 FROM patients WHERE owner_id = ? AND resource_id = ?",
                        (session.owner_id, patient_id),
                    ).fetchone()
                    if patient_exists is None:
                        raise HTTPException(status.HTTP_400_BAD_REQUEST, "missing_patient")
                else:
                    raise HTTPException(status.HTTP_400_BAD_REQUEST, "missing_patient")
                if resource_type == "Coverage":
                    resource["beneficiary"] = {"reference": f"Patient/{patient_id}"}
                else:
                    resource["subject"] = {"reference": f"Patient/{patient_id}"}
                if decision.action == "new":
                    resource_id = str(uuid.uuid4())
                    resource["id"] = resource_id
                    if resource_type == "DocumentReference":
                        resource = store_document_blob(resource, session.key)
                    _record_resource(
                        connection, session, resource_type, resource_id, patient_id, resource,
                        {
                            "source": preview["source"],
                            "original_id": item["original_id"],
                            "imported_at": imported_at,
                            "import_id": import_id,
                        },
                    )
                    summary["resource_count"] += 1
                    summary["field_count"] += len(_import_field_values(resource))
                    continue

                table, _ = TABLES[resource_type]
                match_info = next(
                    (match for match in item.get("matches", []) if match["id"] == decision.target_id),
                    None,
                )
                if not match_info:
                    raise HTTPException(status.HTTP_400_BAD_REQUEST, "import_match_not_allowed")
                row = connection.execute(
                    f'SELECT patient_id, payload FROM "{table}" WHERE owner_id = ? AND resource_id = ?',
                    (session.owner_id, decision.target_id),
                ).fetchone()
                expected = next(
                    (old for old_id, old in preview["existing"].get(resource_type, []) if old_id == decision.target_id),
                    None,
                )
                if row is None or expected is None:
                    raise HTTPException(status.HTTP_409_CONFLICT, "import_target_changed")
                if row["patient_id"] != patient_id:
                    raise HTTPException(status.HTTP_409_CONFLICT, "import_patient_mismatch")
                existing = _open_resource(session.key, table, decision.target_id, row["payload"])
                if import_source_hash(json.dumps(existing, sort_keys=True)) != import_source_hash(json.dumps(expected, sort_keys=True)):
                    raise HTTPException(status.HTTP_409_CONFLICT, "import_target_changed")
                allowed_fields = {field["path"] for field in match_info["field_options"]}
                if not set(decision.fields).issubset(allowed_fields):
                    raise HTTPException(status.HTTP_400_BAD_REQUEST, "import_field_not_allowed")
                resource = _merge_import_fields(existing, resource, set(decision.fields))
                resource["id"] = decision.target_id
                if resource_type == "Coverage":
                    resource["beneficiary"] = {"reference": f"Patient/{patient_id}"}
                    if resource.get("status") not in {"active", "cancelled", "draft", "entered-in-error"}:
                        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid_coverage_status")
                    if not isinstance(resource.get("payor"), list) or not resource["payor"]:
                        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid_payor")
                elif resource_type in {"MedicationStatement", "DocumentReference"}:
                    resource["subject"] = {"reference": f"Patient/{patient_id}"}
                if resource_type == "DocumentReference":
                    resource = store_document_blob(resource, session.key)
                prior = _open(session.key, table, decision.target_id, row["payload"]).get("provenance")
                connection.execute(
                    f'UPDATE "{table}" SET patient_id = ?, payload = ? WHERE owner_id = ? AND resource_id = ?',
                    (
                        patient_id,
                        _seal_resource(session.key, table, decision.target_id, resource, {
                            "source": preview["source"],
                            "original_id": item["original_id"],
                            "imported_at": imported_at,
                            "import_id": import_id,
                            "previous": prior,
                        }),
                        session.owner_id,
                        decision.target_id,
                    ),
                )
                _audit(connection, session.owner_id, session.key, "FHIR_UPDATED", {
                    "resource_type": resource_type,
                    "resource_id": decision.target_id,
                    "source": preview["source"],
                })
                _outbox(connection, session.owner_id, session.key, "fhir.updated.v1", decision.target_id)
                summary["resource_count"] += 1
                summary["field_count"] += len(decision.fields)
            _audit(connection, session.owner_id, session.key, "FHIR_IMPORT", {
                "import_id": import_id,
                "source": preview["source"],
                "resource_count": summary["resource_count"],
                "field_count": summary["field_count"],
                "unsupported_count": summary["unsupported_count"],
                "warning_count": summary["warning_count"],
            })
        return summary

    @app.get("/api/v1/export/fhir", tags=["Export"])
    def export_fhir(session: SessionDependency) -> dict[str, Any]:
        resource_tables = (
            ("Patient", "patients"),
            ("Coverage", "coverages"),
            ("DocumentReference", "document_references"),
            ("MedicationStatement", "medication_statements"),
        )
        entries = []
        with transaction(db_path) as connection:
            for resource_type, _ in resource_tables:
                _authorize(connection, session, resource_type, "read")
            for resource_type, table in resource_tables:
                rows = connection.execute(
                    f"SELECT resource_id, payload FROM {table} "
                    "WHERE owner_id = ? ORDER BY created_at",
                    (session.owner_id,),
                ).fetchall()
                for row in rows:
                    resource = _open_resource(
                        session.key, table, row["resource_id"], row["payload"]
                    )
                    if resource_type == "DocumentReference":
                        resource = load_document_blob(resource, session.key)
                    entries.append({
                        "fullUrl": f"urn:uuid:{row['resource_id']}",
                        "resource": resource,
                    })
                    _audit(connection, session.owner_id, session.key, "FHIR_READ", {
                        "resource_type": resource_type,
                        "resource_id": row["resource_id"],
                    })
            _audit(connection, session.owner_id, session.key, "FHIR_EXPORT", {
                "resource_types": [resource_type for resource_type, _ in resource_tables],
                "resource_count": len(entries),
            })
        return {
            "resourceType": "Bundle",
        "identifier": {
            "system": "urn:lifeledger:export",
            "value": "LifeLedger FHIR export",
        },
            "type": "collection",
            "entry": entries,
        }

    @app.get(
        "/api/v1/patients/{patient_id}/timeline",
        response_model=list[TimelineEntry],
        tags=["Timeline"],
    )
    def timeline(patient_id: str, session: SessionDependency) -> list[dict[str, Any]]:
        with transaction(db_path) as connection:
            for resource_type in ("Patient", "DocumentReference", "MedicationStatement"):
                _authorize(connection, session, resource_type, "read")
            patient = connection.execute(
                "SELECT resource_id, created_at, payload FROM patients "
                "WHERE owner_id = ? AND resource_id = ?",
                (session.owner_id, patient_id),
            ).fetchone()
            if patient is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "patient_not_found")
            records = [{
                "occurred_at": patient["created_at"],
                "resource_type": "Patient",
                "resource": _open_resource(session.key, "patients", patient_id, patient["payload"]),
            }]
            for resource_type, table in (
                ("DocumentReference", "document_references"),
                ("MedicationStatement", "medication_statements"),
            ):
                rows = connection.execute(
                    f"SELECT resource_id, created_at, payload FROM {table} "
                    "WHERE owner_id = ? AND patient_id = ?",
                    (session.owner_id, patient_id),
                ).fetchall()
                for row in rows:
                    _audit(connection, session.owner_id, session.key, "FHIR_READ", {
                        "resource_type": resource_type,
                        "resource_id": row["resource_id"],
                    })
                records.extend({
                    "occurred_at": row["created_at"],
                    "resource_type": resource_type,
                    "resource": _open_resource(session.key, table, row["resource_id"], row["payload"]),
                } for row in rows)
            _audit(connection, session.owner_id, session.key, "TIMELINE_READ", {
                "patient_id": patient_id,
            })
            return sorted(records, key=lambda record: record["occurred_at"], reverse=True)

    @app.post("/api/v1/consent/revoke", status_code=status.HTTP_204_NO_CONTENT, tags=["Consent"])
    def revoke_consent(session: SessionDependency) -> Response:
        with transaction(db_path) as connection:
            _check_session(connection, session)
            rows = connection.execute(
                "SELECT consent_id FROM consent WHERE owner_id = ? AND status = 'ACTIVE'",
                (session.owner_id,),
            ).fetchall()
            connection.execute(
                "UPDATE consent SET status = 'REVOKED' WHERE owner_id = ?",
                (session.owner_id,),
            )
            _audit(connection, session.owner_id, session.key, "CONSENT_REVOKED", {
                "consent_ids": [row["consent_id"] for row in rows],
            })
            _outbox(
                connection,
                session.owner_id,
                session.key,
                "consent.revoked.v1",
                session.owner_id,
            )
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @app.post(
        "/api/v1/backup",
        response_model=BackupResponse,
        tags=["Backup"],
    )
    @serialized_database_state
    def create_backup(
        request: BackupCreate, session: SessionDependency
    ) -> dict[str, str]:
        require_backup_recovery_confirmation(request.recovery_secret_confirmed)
        with transaction(db_path) as db:
            _authorize(db, session, "Backup", "create")
            for row in db.execute("SELECT resource_id, payload FROM document_references"):
                resource = _open_resource(session.key, "document_references", row["resource_id"], row["payload"])
                url = resource["content"][0]["attachment"].get("url")
                if isinstance(url, str) and url.startswith(LOCAL_BLOB_URL_PREFIX):
                    raise HTTPException(status.HTTP_409_CONFLICT, "streaming_backup_required")
            _audit(db, session.owner_id, session.key, "BACKUP_CREATED", {})
            _outbox(
                db,
                session.owner_id,
                session.key,
                "backup.created.v1",
                session.owner_id,
            )
        descriptor, temporary_name = tempfile.mkstemp(
            prefix="lifeledger-backup-", suffix=".sqlite3", dir=db_path.parent
        )
        os.close(descriptor)
        temporary_path = Path(temporary_name)
        try:
            with connection(db_path, session.key) as source:
                destination = connect_encrypted(
                    temporary_path, session.key, create=True
                )
                try:
                    source.backup(destination)
                    snapshot_password_wrapper(destination)
                    try:
                        snapshot_identity(destination, session.owner_id, session.key)
                    except (OSError, RuntimeError, ValueError, InvalidTag) as exc:
                        LOGGER.warning("Identity backup failed: %s", type(exc).__name__)
                        raise HTTPException(
                            status.HTTP_503_SERVICE_UNAVAILABLE, "identity_backup_unavailable"
                        ) from exc
                    destination.commit()
                    verify_integrity(destination)
                finally:
                    destination.close()
            if temporary_path.stat().st_size > MAX_BACKUP_DATABASE_BYTES:
                raise HTTPException(
                    status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "backup_size_out_of_range"
                )
            encrypted_database = temporary_path.read_bytes()
        finally:
            temporary_path.unlink(missing_ok=True)
            Path(f"{temporary_path}-wal").unlink(missing_ok=True)
            Path(f"{temporary_path}-shm").unlink(missing_ok=True)
            Path(f"{temporary_path}-journal").unlink(missing_ok=True)
        backup_id = str(uuid.uuid4())
        salt = new_salt()
        wrapped_dek = encrypt_bytes(
            derive_key(request.passphrase, salt),
            session.key,
            _backup_wrapper_aad(backup_id, 1),
        )
        nonce = os.urandom(12)
        ciphertext = AESGCM(derive_backup_object_key(session.key)).encrypt(
            nonce, encrypted_database, _backup_payload_aad(backup_id, 1)
        )
        envelope = {
            "format": "lifledger-backup",
            "version": 2,
            "backup_id": backup_id,
            "key_version": 1,
            "kdf": {
                "name": "Argon2id",
                "time_cost": ARGON2_TIME_COST,
                "memory_kib": ARGON2_MEMORY_KIB,
                "parallelism": ARGON2_PARALLELISM,
                "salt": b64encode(salt),
            },
            "wrapped_dek": b64encode(wrapped_dek),
            "cipher": {"name": "AES-256-GCM", "nonce": b64encode(nonce)},
            "ciphertext": b64encode(ciphertext),
        }
        packed = json.dumps(envelope, separators=(",", ":"), sort_keys=True).encode()
        return {"backup_base64": b64encode(packed), "sha256": hashlib.sha256(packed).hexdigest()}

    @app.post("/api/v1/backup/file", status_code=204, tags=["Backup"])
    @serialized_database_state
    def create_file_backup(request: BackupFileCreate, session: SessionDependency) -> Response:
        destination = Path(request.path)
        require_backup_recovery_confirmation(request.recovery_secret_confirmed)
        try:
            with transaction(db_path, session.key) as db:
                _authorize(db, session, "Backup", "create")
                blobs = referenced_blobs(db, session.key)
                _audit(db, session.owner_id, session.key, "BACKUP_CREATED", {})
                _outbox(db, session.owner_id, session.key, "backup.created.v1", session.owner_id)
            with tempfile.TemporaryDirectory(prefix="lifeledger-snapshot-", dir=db_path.parent) as work:
                snapshot = Path(work) / "snapshot.sqlite3"
                with connection(db_path, session.key) as source:
                    copy = connect_encrypted(snapshot, session.key, create=True)
                    try:
                        source.backup(copy)
                        snapshot_password_wrapper(copy)
                        snapshot_identity(copy, session.owner_id, session.key)
                        copy.commit()
                        verify_integrity(copy)
                        verify_backup_blob_set(copy, session.key, blobs)
                    finally:
                        copy.close()
                create_backup_file(destination, request.passphrase, session.key, snapshot, blobs)
        except (OSError, sqlite.Error, RuntimeError, ValueError, InvalidTag) as exc:
            LOGGER.warning("File backup failed: %s", type(exc).__name__)
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "backup_file_failed") from exc
        return Response(status_code=204)

    @app.post(
        "/api/v1/backup/file/verify",
        response_model=BackupFileVerification,
        tags=["Backup"],
    )
    def verify_created_file_backup(
        request: BackupFileRequest, session: SessionDependency
    ) -> BackupFileVerification:
        with transaction(db_path, session.key) as db:
            _authorize(db, session, "Backup", "create")
        path = Path(request.path)
        try:
            with open_verified_backup_file(path, request.passphrase):
                pass
            content = path.read_bytes()
        except (OSError, ValueError, BackupIntegrityError) as exc:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "backup_write_verification_failed",
            ) from exc
        return BackupFileVerification(
            path=str(path),
            size_bytes=len(content),
            sha256=hashlib.sha256(content).hexdigest(),
        )

    @app.post(
        "/api/v1/backup/file/catalog",
        response_model=list[BackupHistoryEntry],
        tags=["Backup"],
    )
    def catalog_compatible_backups(
        request: BackupCatalogRequest, session: SessionDependency
    ) -> list[BackupHistoryEntry]:
        with transaction(db_path, session.key) as db:
            _authorize(db, session, "Backup", "restore")
            current_owner = _owner_row(db)
            if current_owner is None:
                raise HTTPException(status.HTTP_409_CONFLICT, "owner_setup_required")
        compatible: list[BackupHistoryEntry] = []
        for raw_path in request.paths:
            path = Path(raw_path)
            if path.suffix.lower() != ".llbackup" or not path.is_file():
                continue
            try:
                with open_verified_backup_file(path, request.passphrase) as (source, _, key):
                    candidate = _owner_row(source)
                    if (
                        candidate is None
                        or candidate["owner_id"] != session.owner_id
                        or not hmac.compare_digest(key, session.key)
                    ):
                        continue
                    with transaction(db_path, session.key) as target:
                        check_backup_schema(source, target)
                modified = datetime.fromtimestamp(
                    path.stat().st_mtime, timezone.utc
                ).isoformat()
                compatible.append(BackupHistoryEntry(
                    path=str(path), saved_at=modified
                ))
            except (OSError, sqlite.Error, ValueError, BackupIntegrityError):
                continue
        return compatible

    @app.post("/api/v1/backup/file/validate", status_code=204, tags=["Backup"])
    @serialized_database_state
    def validate_file_backup(request: BackupFileRequest, session: SessionDependency) -> Response:
        try:
            with open_verified_backup_file(Path(request.path), request.passphrase) as (source, _, _):
                with transaction(db_path, session.key) as target:
                    _authorize(target, session, "Backup", "restore")
                    check_backup_schema(source, target)
        except (OSError, sqlite.Error, ValueError) as exc:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "invalid_backup") from exc
        return Response(status_code=204)

    @app.post("/api/v1/backup/file/restore", status_code=204, tags=["Backup"])
    @serialized_database_state
    def restore_file_backup(request: BackupFileReplace, session: SessionDependency) -> Response:
        try:
            with open_verified_backup_file(Path(request.path), request.passphrase) as (source, blobs, key):
                source_owner = _owner_row(source)
                if not hmac.compare_digest(key, session.key) or source_owner is None or source_owner["owner_id"] != session.owner_id:
                    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_backup")
                saved_identity = check_replacement_identity(source, key, session)
                with transaction(db_path, session.key) as target:
                    _authorize(target, session, "Backup", "restore")
                    check_backup_schema(source, target)
                    current_owner = _owner_row(target)
                    if current_owner is None or current_owner["owner_id"] != session.owner_id:
                        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_credentials")
                    step = verify_restore_authentication(current_owner, session, request, target)
                    merge_replacement_identity(session, saved_identity)
                    install_verified_blobs(blobs)
                    for table in reversed(BACKUP_TABLES):
                        if table != "identity_owner":
                            target.execute(f'DELETE FROM "{table}"')
                    copy_backup_tables(source, target, include_owner=False)
                    restored_step = source_owner["last_totp_step"]
                    target.execute(
                        "UPDATE identity_owner SET last_totp_step = ? WHERE owner_id = ?",
                        (max(step, current_owner["last_totp_step"] or 0, restored_step or 0), session.owner_id),
                    )
                    _audit(target, session.owner_id, session.key, "BACKUP_RESTORED", {})
        except (OSError, sqlite.Error, ValueError) as exc:
            LOGGER.warning("File restore failed: %s", type(exc).__name__)
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "invalid_backup") from exc
        sessions.clear()
        return Response(status_code=204)

    def stage_file_backup(
        source: sqlite.Connection, key: bytes, staging: Path,
        *, current_owner_id: str | None = None, totp_step: int | None = None,
        recover_identity: bool = False,
    ) -> Path | None:
        staged = initialize_database(staging, key)
        try:
            check_backup_schema(source, staged)
            for table in reversed(BACKUP_TABLES):
                staged.execute(f'DELETE FROM "{table}"')
            copy_backup_tables(source, staged)
            additional_password = extract_snapshot_password_wrapper(staged)
            credential_kind = extract_snapshot_credential_kind(staged)
            identity_stage = stage_recovered_identity(staged, key) if recover_identity else None
            staged.execute("DELETE FROM metadata WHERE key = ?", (BACKUP_IDENTITY_STATE_KEY,))
            owner = _owner_row(staged)
            if owner is None or not owner["confirmed"] or len(owner["kdf_salt"]) != 16 or len(owner["wrapped_key"]) != 60:
                raise BackupIntegrityError("Invalid backup owner credentials.")
            if owner["owner_id"] == current_owner_id and totp_step is not None:
                staged.execute(
                    "UPDATE identity_owner SET last_totp_step = ? WHERE owner_id = ?",
                    (max(totp_step, owner["last_totp_step"] or 0), current_owner_id),
                )
            staged.commit()
            verify_integrity(staged)
            write_bootstrap(
                staging, owner_id=owner["owner_id"], salt=bytes(owner["kdf_salt"]),
                wrapped_key=bytes(owner["wrapped_key"]), owner_confirmed=True,
                credential_kind=(
                    credential_kind
                    if credential_kind != "unknown"
                    else "recovery" if additional_password else "unknown"
                ),
                additional_password=additional_password,
                mfa_policy=database_mfa_policy(staged),
            )
        finally:
            staged.close()
        return identity_stage

    def cleanup_staged_database(staging: Path) -> None:
        for path in (staging, bootstrap_path(staging), Path(f"{staging}-wal"),
                     Path(f"{staging}-shm"), Path(f"{staging}-journal"),
                     Path(f"{db_path}.recovery.identity")):
            path.unlink(missing_ok=True)

    @app.post("/api/v1/backup/file/recover", status_code=204, tags=["Backup"])
    @serialized_database_state
    def recover_file_backup(request: BackupFileRequest) -> Response:
        _, _, reset_required = owner_status_state()
        if reset_required or db_path.exists() or bootstrap_path(db_path).exists():
            raise HTTPException(status.HTTP_409_CONFLICT, "recovery_database_not_empty")
        if identity_path.exists():
            raise HTTPException(status.HTTP_409_CONFLICT, "recovery_identity_not_empty")
        staging = Path(f"{db_path}.recovery")
        if staging.exists() or bootstrap_path(staging).exists():
            raise HTTPException(status.HTTP_409_CONFLICT, "synthetic_database_reset_required")
        marker = Path(f"{db_path}.recovery-in-progress")
        try:
            with open_verified_backup_file(Path(request.path), request.passphrase) as (source, blobs, key):
                identity_stage = stage_file_backup(source, key, staging, recover_identity=True)
                install_verified_blobs(blobs)
                marker.write_text("recover-identity" if identity_stage else "recover", encoding="ascii")
                try:
                    if identity_stage is not None:
                        os.replace(identity_stage, identity_path)
                    os.replace(staging, db_path)
                    os.replace(bootstrap_path(staging), bootstrap_path(db_path))
                    marker.unlink()
                except Exception:
                    recover_interrupted_backup_replacement(db_path)
                    raise
        except (OSError, sqlite.Error, ValueError) as exc:
            LOGGER.warning("File recovery failed: %s", type(exc).__name__)
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "invalid_backup") from exc
        finally:
            cleanup_staged_database(staging)
        sessions.clear()
        return Response(status_code=204)

    @app.post("/api/v1/backup/file/replace", status_code=204, tags=["Backup"])
    @serialized_database_state
    def replace_file_backup(request: BackupFileReplace, session: SessionDependency) -> Response:
        staging = Path(f"{db_path}.replace")
        previous = Path(f"{db_path}.replace-old")
        marker = Path(f"{db_path}.replace-in-progress")
        if any(path.exists() for path in (staging, bootstrap_path(staging), previous, bootstrap_path(previous), marker)):
            raise HTTPException(status.HTTP_409_CONFLICT, "synthetic_database_reset_required")
        try:
            with open_verified_backup_file(Path(request.path), request.passphrase) as (source, blobs, key):
                source_owner = _owner_row(source)
                if source_owner is None or not source_owner["confirmed"]:
                    raise HTTPException(status.HTTP_400_BAD_REQUEST, "invalid_backup")
                if source_owner["owner_id"] != session.owner_id and identity_path.exists():
                    raise HTTPException(status.HTTP_409_CONFLICT, "identity_restore_not_supported")
                saved_identity = check_replacement_identity(source, key, session)
                with transaction(db_path, session.key) as target:
                    _authorize(target, session, "Backup", "restore")
                    check_backup_schema(source, target)
                    owner = _owner_row(target)
                    if owner is None or owner["owner_id"] != session.owner_id or not owner["confirmed"]:
                        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_credentials")
                    step = verify_restore_authentication(owner, session, request, target)
                merge_replacement_identity(session, saved_identity)
                stage_file_backup(source, key, staging, current_owner_id=session.owner_id, totp_step=step)
                install_verified_blobs(blobs)
                marker.write_text("replace", encoding="ascii")
                try:
                    os.replace(db_path, previous)
                    os.replace(bootstrap_path(db_path), bootstrap_path(previous))
                    os.replace(staging, db_path)
                    os.replace(bootstrap_path(staging), bootstrap_path(db_path))
                    marker.unlink()
                except Exception:
                    recover_interrupted_backup_replacement(db_path)
                    raise
                previous.unlink(missing_ok=True)
                bootstrap_path(previous).unlink(missing_ok=True)
        except (OSError, sqlite.Error, ValueError) as exc:
            LOGGER.warning("File replacement failed: %s", type(exc).__name__)
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "invalid_backup") from exc
        finally:
            cleanup_staged_database(staging)
        sessions.clear()
        return Response(status_code=204)

    @app.post("/api/v1/backup/saved", response_model=BackupHistoryEntry, tags=["Backup"])
    def record_saved_backup(
        request: BackupFileRegistration, session: SessionDependency
    ) -> dict[str, str]:
        with transaction(db_path) as db:
            _authorize(db, session, "Backup", "create")
        path = Path(request.path).resolve()
        protected = {
            db_path.resolve(),
            bootstrap_path(db_path).resolve(),
            identity_path.resolve(),
            Path(f"{identity_path}.lock").resolve(),
        }
        if path in protected or path.suffix.lower() != ".llbackup" or path.is_symlink() or not path.is_file():
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, "backup_path_not_allowed"
            )
        try:
            actual_digest = hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError as exc:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, "backup_file_unavailable"
            ) from exc
        if not hmac.compare_digest(actual_digest, request.sha256):
            raise HTTPException(
                status.HTTP_409_CONFLICT, "backup_file_changed"
            )
        try:
            with open_verified_backup_file(path, request.passphrase) as (
                source, _, backup_key
            ):
                owner = _owner_row(source)
                if (
                    owner is None
                    or owner["owner_id"] != session.owner_id
                    or not hmac.compare_digest(backup_key, session.key)
                ):
                    raise HTTPException(
                        status.HTTP_409_CONFLICT, "backup_owner_mismatch"
                    )
        except HTTPException:
            raise
        except (OSError, sqlite.Error, ValueError) as exc:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, "backup_path_not_allowed"
            ) from exc
        backup_id = hashlib.sha256(
            path.as_posix().encode() + b"\0" + bytes.fromhex(request.sha256)
        ).hexdigest()
        with transaction(db_path) as db:
            _audit(db, session.owner_id, session.key, "BACKUP_SAVED", {
                "path": str(path),
                "sha256": request.sha256,
                "backup_id": backup_id,
            })
            saved_at = db.execute(
                "SELECT occurred_at FROM audit WHERE rowid = last_insert_rowid()"
            ).fetchone()["occurred_at"]
        return {"saved_at": saved_at, "path": str(path), "backup_id": backup_id}

    @app.get("/api/v1/backup/history", response_model=list[BackupHistoryEntry], tags=["Backup"])
    def backup_history(session: SessionDependency) -> list[dict[str, str]]:
        with transaction(db_path) as db:
            _authorize(db, session, "Backup", "create")
            rows = db.execute(
                "SELECT event_id, event_type, occurred_at, payload FROM audit "
                "WHERE owner_id = ? AND event_type IN ('BACKUP_SAVED', 'BACKUP_DELETED') "
                "ORDER BY rowid DESC",
                (session.owner_id,),
            ).fetchall()
            current: dict[str, dict[str, str]] = {}
            deleted: set[str] = set()
            for row in rows:
                path = _open(
                    session.key, "audit", row["event_id"], row["payload"]
                )["path"]
                event_type = row["event_type"]
                if event_type == "BACKUP_DELETED":
                    deleted.add(path)
                elif path not in deleted and path not in current:
                    payload = _open(
                        session.key, "audit", row["event_id"], row["payload"]
                    )
                    current[path] = {
                        "saved_at": row["occurred_at"],
                        "path": path,
                        "backup_id": payload.get("backup_id"),
                    }
                if len(current) >= 100:
                    break
            return list(current.values())

    @app.delete("/api/v1/backup/history", tags=["Backup"])
    def delete_saved_backup(request: BackupDelete, session: SessionDependency) -> Response:
        identity = IdentityStore(identity_path, session.owner_id)
        verify_session_reauthentication(session, request, identity)
        expected_sha256 = ""
        backup_id = ""
        with transaction(db_path) as db:
            _authorize(db, session, "Backup", "create")
            for row in db.execute(
                "SELECT event_id, event_type, payload FROM audit "
                "WHERE owner_id = ? AND event_type IN ('BACKUP_SAVED', 'BACKUP_DELETED') "
                "ORDER BY rowid ASC",
                (session.owner_id,),
            ).fetchall():
                payload = _open(
                    session.key, "audit", row["event_id"], row["payload"]
                )
                if payload["path"] != request.path:
                    continue
                if row["event_type"] == "BACKUP_DELETED":
                    expected_sha256 = ""
                    backup_id = ""
                else:
                    expected_sha256 = payload.get("sha256", "")
                    backup_id = payload.get("backup_id", "")
        if not expected_sha256 or not backup_id:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "backup_not_currently_recorded"
            )
        target = Path(request.path)
        target = target.resolve()
        if (
            target.suffix.lower() != ".llbackup"
            or target.is_symlink()
            or not expected_sha256
            or not backup_id
        ):
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, "backup_target_not_verified"
            )
        try:
            if not hmac.compare_digest(
                hashlib.sha256(target.read_bytes()).hexdigest(),
                expected_sha256,
            ):
                raise HTTPException(
                    status.HTTP_409_CONFLICT, "backup_file_changed"
                )
        except FileNotFoundError:
            pass
        staged_delete = target.with_name(f".{target.name}.{uuid.uuid4().hex}.delete")
        moved = False
        try:
            with transaction(db_path) as db:
                _authorize(db, session, "Backup", "create")
                known = False
                deleted = False
                expected_sha256 = ""
                backup_id = ""
                rows = db.execute(
                    "SELECT event_id, event_type, payload FROM audit "
                    "WHERE owner_id = ? AND event_type IN ('BACKUP_SAVED', 'BACKUP_DELETED') "
                    "ORDER BY rowid ASC",
                    (session.owner_id,),
                ).fetchall()
                for row in rows:
                    path = _open(
                        session.key, "audit", row["event_id"], row["payload"]
                    )["path"]
                    if path != request.path:
                        continue
                    known = row["event_type"] == "BACKUP_SAVED"
                    deleted = row["event_type"] == "BACKUP_DELETED"
                    payload = _open(
                        session.key, "audit", row["event_id"], row["payload"]
                    )
                    expected_sha256 = payload.get("sha256", "")
                    backup_id = payload.get("backup_id", "")
                if not known or deleted:
                    raise HTTPException(
                        status.HTTP_409_CONFLICT, "backup_not_currently_recorded"
                    )
                try:
                    os.replace(target, staged_delete)
                    moved = True
                except FileNotFoundError:
                    pass
                except OSError as exc:
                    raise HTTPException(
                        status.HTTP_503_SERVICE_UNAVAILABLE, "backup_delete_failed"
                    ) from exc
                _audit(
                    db,
                    session.owner_id,
                    session.key,
                    "BACKUP_DELETED",
                    {"path": request.path, "backup_id": backup_id},
                )
        except Exception:
            if moved and staged_delete.exists() and not target.exists():
                os.replace(staged_delete, target)
            raise
        if moved:
            staged_delete.unlink(missing_ok=True)
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @app.post("/api/v1/backup/restore", status_code=status.HTTP_204_NO_CONTENT, tags=["Backup"])
    @serialized_database_state
    def restore_backup(request: BackupReplace, session: SessionDependency) -> Response:
        with open_backup_database(request) as (source, backup_key):
            if not hmac.compare_digest(backup_key, session.key):
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_backup")
            try:
                saved_identity = check_replacement_identity(source, backup_key, session)
            except (OSError, RuntimeError, ValueError) as exc:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "invalid_backup") from exc
            source_owner = _owner_row(source)
            if (
                source_owner is None
                or source_owner["owner_id"] != session.owner_id
                or not source_owner["confirmed"]
            ):
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_backup")
            with transaction(db_path) as target:
                _authorize(target, session, "Backup", "restore")
                check_backup_schema(source, target)
                current_owner = _owner_row(target)
                if current_owner is None or current_owner["owner_id"] != session.owner_id:
                    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_credentials")
                step = verify_restore_authentication(current_owner, session, request, target)
                merge_replacement_identity(session, saved_identity)
                prior_totp_step = current_owner["last_totp_step"]
                restored_totp_step = source_owner["last_totp_step"]
                for table in reversed(BACKUP_TABLES):
                    if table != "identity_owner":
                        target.execute(f'DELETE FROM "{table}"')
                copy_backup_tables(source, target, include_owner=False)
                target.execute(
                    "UPDATE identity_owner SET last_totp_step = ? WHERE owner_id = ?",
                    (
                        max(step, prior_totp_step or 0, restored_totp_step or 0),
                        session.owner_id,
                    ),
                )
                _audit(target, session.owner_id, session.key, "BACKUP_RESTORED", {})
        sessions.clear()
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @app.post(
        "/api/v1/backup/recover",
        status_code=status.HTTP_204_NO_CONTENT,
        tags=["Backup"],
        description="Recover into an empty local database, then unlock using the backed-up Owner credentials.",
    )
    def recover_backup(request: BackupRestore) -> Response:
        with database_state_lock:
            _, _, reset_required = owner_status_state()
            if reset_required or db_path.exists() or bootstrap_path(db_path).exists():
                raise HTTPException(
                    status.HTTP_409_CONFLICT, "recovery_database_not_empty"
                )
            if identity_path.exists():
                raise HTTPException(status.HTTP_409_CONFLICT, "recovery_identity_not_empty")
            staging_database = Path(f"{db_path}.recovery")
            staging_bootstrap = bootstrap_path(staging_database)
            if staging_database.exists() or staging_bootstrap.exists():
                raise HTTPException(
                    status.HTTP_409_CONFLICT, "synthetic_database_reset_required"
                )
            try:
                with open_backup_database(request) as (source, data_key):
                    staged = initialize_database(staging_database, data_key)
                    try:
                        try:
                            check_backup_schema(source, staged)
                        except ValueError as exc:
                            raise HTTPException(
                                status.HTTP_400_BAD_REQUEST, "invalid_backup"
                            ) from exc
                        for table in reversed(BACKUP_TABLES):
                            staged.execute(f'DELETE FROM "{table}"')
                        copy_backup_tables(source, staged)
                        additional_password = extract_snapshot_password_wrapper(staged)
                        credential_kind = extract_snapshot_credential_kind(staged)
                        identity_stage = stage_recovered_identity(staged, data_key)
                        restored_owner = _owner_row(staged)
                        if (
                            restored_owner is None
                            or not restored_owner["confirmed"]
                            or len(restored_owner["kdf_salt"]) != 16
                            or len(restored_owner["wrapped_key"]) != 60
                        ):
                            raise HTTPException(
                                status.HTTP_400_BAD_REQUEST, "invalid_backup"
                            )
                        owner_id = restored_owner["owner_id"]
                        owner_salt = bytes(restored_owner["kdf_salt"])
                        owner_wrapped_key = bytes(restored_owner["wrapped_key"])
                        restored_mfa_policy = database_mfa_policy(staged)
                        staged.commit()
                        verify_integrity(staged)
                    finally:
                        staged.close()
                    write_bootstrap(
                        staging_database,
                        owner_id=owner_id,
                        salt=owner_salt,
                        wrapped_key=owner_wrapped_key,
                        owner_confirmed=True,
                        credential_kind=(
                            credential_kind
                            if credential_kind != "unknown"
                            else "recovery" if additional_password else "unknown"
                        ),
                        additional_password=additional_password,
                        mfa_policy=restored_mfa_policy,
                    )
                    db_path.parent.mkdir(parents=True, exist_ok=True)
                    recovery_marker = Path(f"{db_path}.recovery-in-progress")
                    recovery_marker.write_text(
                        "recover-identity" if identity_stage else "recover", encoding="ascii"
                    )
                    try:
                        if identity_stage is not None:
                            os.replace(identity_stage, identity_path)
                        os.replace(staging_database, db_path)
                        os.replace(staging_bootstrap, bootstrap_path(db_path))
                        recovery_marker.unlink()
                    except Exception:
                        recover_interrupted_backup_replacement(db_path)
                        raise
            except Exception as exc:
                for candidate in (
                    staging_database,
                    staging_bootstrap,
                    Path(f"{staging_database}-wal"),
                    Path(f"{staging_database}-shm"),
                    Path(f"{staging_database}-journal"),
                    Path(f"{db_path}.recovery.identity"),
                ):
                    candidate.unlink(missing_ok=True)
                if isinstance(exc, (InvalidTag, OSError, sqlite.Error, IdentityStoreError, ValueError)):
                    raise HTTPException(status.HTTP_400_BAD_REQUEST, "invalid_backup") from exc
                raise
            sessions.clear()
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @app.post("/api/v1/backup/validate", status_code=204, tags=["Backup"])
    def validate_backup(request: BackupRestore, session: SessionDependency) -> Response:
        with open_backup_database(request) as (source, _):
            with transaction(db_path) as target:
                _authorize(target, session, "Backup", "restore")
                try:
                    check_backup_schema(source, target)
                except ValueError as exc:
                    raise HTTPException(
                        status.HTTP_400_BAD_REQUEST, "invalid_backup"
                    ) from exc
        return Response(status_code=204)

    @app.post("/api/v1/backup/replace", status_code=204, tags=["Backup"])
    def replace_backup(request: BackupReplace, session: SessionDependency) -> Response:
        with database_state_lock:
            staging_database = Path(f"{db_path}.replace")
            staging_bootstrap = bootstrap_path(staging_database)
            marker = Path(f"{db_path}.replace-in-progress")
            previous_database = Path(f"{db_path}.replace-old")
            previous_bootstrap = bootstrap_path(previous_database)
            if any(
                path.exists()
                for path in (
                    staging_database,
                    staging_bootstrap,
                    marker,
                    previous_database,
                    previous_bootstrap,
                )
            ):
                raise HTTPException(
                    status.HTTP_409_CONFLICT, "synthetic_database_reset_required"
                )
            with open_backup_database(request) as (source, backup_key):
                source_owner = _owner_row(source)
                if source_owner is None or not source_owner["confirmed"]:
                    raise HTTPException(status.HTTP_400_BAD_REQUEST, "invalid_backup")
                if source_owner["owner_id"] != session.owner_id and identity_path.exists():
                    raise HTTPException(status.HTTP_409_CONFLICT, "identity_restore_not_supported")
                try:
                    saved_identity = check_replacement_identity(source, backup_key, session)
                except (OSError, RuntimeError, ValueError) as exc:
                    raise HTTPException(status.HTTP_400_BAD_REQUEST, "invalid_backup") from exc
                with transaction(db_path) as target:
                    _authorize(target, session, "Backup", "restore")
                    try:
                        check_backup_schema(source, target)
                    except ValueError as exc:
                        raise HTTPException(
                            status.HTTP_400_BAD_REQUEST, "invalid_backup"
                        ) from exc
                    current_owner = _owner_row(target)
                    if (
                        current_owner is None
                        or current_owner["owner_id"] != session.owner_id
                        or not current_owner["confirmed"]
                    ):
                        raise HTTPException(
                            status.HTTP_401_UNAUTHORIZED, "invalid_credentials"
                        )
                    step = verify_restore_authentication(current_owner, session, request, target)
                merge_replacement_identity(session, saved_identity)

                try:
                    staged = initialize_database(staging_database, backup_key)
                    try:
                        check_backup_schema(source, staged)
                        for table in reversed(BACKUP_TABLES):
                            staged.execute(f'DELETE FROM "{table}"')
                        copy_backup_tables(source, staged)
                        additional_password = extract_snapshot_password_wrapper(staged)
                        credential_kind = extract_snapshot_credential_kind(staged)
                        staged.execute(
                            "DELETE FROM metadata WHERE key = ?", (BACKUP_IDENTITY_STATE_KEY,)
                        )
                        restored_owner = _owner_row(staged)
                        if restored_owner is None or not restored_owner["confirmed"]:
                            raise HTTPException(
                                status.HTTP_400_BAD_REQUEST, "invalid_backup"
                            )
                        if restored_owner["owner_id"] == session.owner_id:
                            prior_step = restored_owner["last_totp_step"]
                            staged.execute(
                                "UPDATE identity_owner SET last_totp_step = ? "
                                "WHERE owner_id = ?",
                                (
                                    max(step, prior_step or 0),
                                    session.owner_id,
                                ),
                            )
                            restored_owner = _owner_row(staged)
                        staged.commit()
                        verify_integrity(staged)
                        restored_owner_id = restored_owner["owner_id"]
                        restored_salt = bytes(restored_owner["kdf_salt"])
                        restored_wrapped_key = bytes(restored_owner["wrapped_key"])
                        restored_mfa_policy = database_mfa_policy(staged)
                    finally:
                        staged.close()
                    write_bootstrap(
                        staging_database,
                        owner_id=restored_owner_id,
                        salt=restored_salt,
                        wrapped_key=restored_wrapped_key,
                        owner_confirmed=True,
                        credential_kind=(
                            credential_kind
                            if credential_kind != "unknown"
                            else "recovery" if additional_password else "unknown"
                        ),
                        additional_password=additional_password,
                        mfa_policy=restored_mfa_policy,
                    )
                except (OSError, sqlite.Error, ValueError) as exc:
                    LOGGER.exception("Backup replacement staging failed.")
                    for candidate in (
                        staging_database,
                        staging_bootstrap,
                        Path(f"{staging_database}-wal"),
                        Path(f"{staging_database}-shm"),
                        Path(f"{staging_database}-journal"),
                    ):
                        candidate.unlink(missing_ok=True)
                    raise HTTPException(
                        status.HTTP_500_INTERNAL_SERVER_ERROR,
                        "backup_replace_failed",
                    ) from exc
                marker.write_text("replace", encoding="ascii")
                try:
                    os.replace(db_path, previous_database)
                    os.replace(bootstrap_path(db_path), previous_bootstrap)
                    os.replace(staging_database, db_path)
                    os.replace(staging_bootstrap, bootstrap_path(db_path))
                    marker.unlink()
                except Exception:
                    recover_interrupted_backup_replacement(db_path)
                    raise
                previous_database.unlink(missing_ok=True)
                previous_bootstrap.unlink(missing_ok=True)
                sessions.clear()
        return Response(status_code=204)

    @app.get("/api/v1/openapi.json", include_in_schema=False)
    def openapi_json() -> dict[str, Any]:
        return app.openapi()

    def custom_openapi() -> dict[str, Any]:
        if app.openapi_schema:
            return app.openapi_schema
        schema = get_openapi(
            title=app.title,
            version=app.version,
            description=app.description,
            routes=app.routes,
        )
        schema["components"]["schemas"]["ApiError"] = {
            "type": "object",
            "required": ["detail", "message_key", "correlation_id"],
            "properties": {
                "detail": {"type": "string"},
                "message_key": {"type": "string"},
                "correlation_id": {"type": "string"},
            },
        }
        error_response = {
            "description": "Validation Error",
            "content": {
                "application/json": {
                    "schema": {"$ref": "#/components/schemas/ApiError"}
                }
            },
        }
        for path_item in schema["paths"].values():
            for operation in path_item.values():
                responses = operation.get("responses", {})
                if "422" in responses:
                    responses.pop("422")
                    responses["400"] = error_response
        app.openapi_schema = schema
        return schema

    app.openapi = custom_openapi
    nostr_sync.install_nostr(app, SimpleNamespace(
        SessionDependency=SessionDependency,
        SecurityReauthRequest=SecurityReauthRequest,
        IdentityStore=IdentityStore,
        PatientCreate=PatientCreate,
        build_patient_resource=_build_patient_resource,
        seal_resource=_seal_resource,
        open_resource=_open_resource,
        audit=_audit,
        check_session=_check_session,
        check_pairing_session=_check_pairing_session,
        authorize_resource=_authorize,
        verify_session_reauthentication=verify_session_reauthentication,
        transaction=transaction,
        db_path=db_path,
        identity_path=identity_path,
        blobs_dir=blobs_dir,
        record_resource=_record_resource,
    ))
    return app


app = create_app()


def parse_ipc_bootstrap(payload: bytes) -> tuple[bytes, str, str]:
    try:
        bootstrap = json.loads(payload)
        secret = bytes.fromhex(bootstrap["ipc_secret"])
        certificate_pem = bootstrap["certificate_pem"]
        private_key_pem = bootstrap["private_key_pem"]
    except (
        UnicodeDecodeError,
        json.JSONDecodeError,
        KeyError,
        TypeError,
        ValueError,
    ) as exc:
        raise RuntimeError("Invalid host IPC initialization") from exc
    if (
        len(secret) != 32
        or not isinstance(certificate_pem, str)
        or not certificate_pem.startswith("-----BEGIN CERTIFICATE-----")
        or not isinstance(private_key_pem, str)
        or not private_key_pem.startswith("-----BEGIN PRIVATE KEY-----")
    ):
        raise RuntimeError("Invalid host IPC initialization")
    return secret, certificate_pem, private_key_pem


def run() -> None:
    import argparse
    import sys
    import tempfile

    import uvicorn

    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=int(os.environ.get("LIFELEDGER_PORT", "8765")))
    parser.add_argument("--ipc-stdin", action="store_true")
    arguments = parser.parse_args()
    if arguments.ipc_stdin:
        bootstrap_line = sys.stdin.buffer.readline(65537)
        if len(bootstrap_line) > 65536 or not bootstrap_line.endswith(b"\n"):
            raise RuntimeError("Invalid host IPC initialization")
        secret, certificate_pem, private_key_pem = parse_ipc_bootstrap(
            bootstrap_line
        )
        app.state.ipc_secret = secret
        app.state.dev_api = False
        with tempfile.TemporaryDirectory(prefix="lifeledger-tls-") as directory:
            certificate_path = Path(directory) / "server-cert.pem"
            private_key_path = Path(directory) / "server-key.pem"
            certificate_path.write_text(certificate_pem, encoding="ascii")
            private_key_path.write_text(private_key_pem, encoding="ascii")
            if os.name != "nt":
                private_key_path.chmod(0o600)
            server_config = uvicorn.Config(
                app,
                host="127.0.0.1",
                port=arguments.port,
                reload=False,
                log_level="info",
                ssl_certfile=str(certificate_path),
                ssl_keyfile=str(private_key_path),
            )
            server_config.load()
            private_key_path.unlink()
            certificate_path.unlink()
            uvicorn.Server(server_config).run()
    elif os.environ.get("LIFELEDGER_DEV_MODE") != "1":
        raise RuntimeError("Use the Tauri host to start the protected API service")
    else:
        uvicorn.run(
            app,
            host="127.0.0.1",
            port=arguments.port,
            reload=False,
            log_level="info",
        )


if __name__ == "__main__":
    run()
