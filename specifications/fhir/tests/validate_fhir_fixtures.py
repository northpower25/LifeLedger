"""Basic structural validation for the synthetic FHIR fixture foundation."""

import base64
import hashlib
import json
import re
from datetime import date
from pathlib import Path


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
SPRINT02_FIXTURES = FIXTURES / "valid"
INVALID_SPRINT02_FIXTURES = FIXTURES / "invalid"

VALID_STATUSES = {
    "active",
    "completed",
    "entered-in-error",
    "intended",
    "on-hold",
    "stopped",
    "unknown",
    "not-taken",
}


def load(name: str) -> list[dict]:
    with (FIXTURES / name).open(mode="r", encoding="utf-8") as handle:
        resources = json.load(handle)
    assert isinstance(resources, list)
    assert len(resources) == 10
    return resources


def synthetic(resource: dict) -> bool:
    extensions = resource.get("extension", [])
    return any(
        extension.get("url") == "urn:lifeledger:synthetic-data"
        and extension.get("valueBoolean") is True
        for extension in extensions
    )


def validate_patient(resource: dict) -> bool:
    names = resource.get("name")
    valid_name = (
        isinstance(names, list)
        and bool(names)
        and all(
            isinstance(name, dict)
            and isinstance(name.get("text"), str)
            and bool(name["text"])
            for name in names
        )
    )
    return (
        resource.get("resourceType") == "Patient"
        and isinstance(resource.get("id"), str)
        and isinstance(resource.get("active"), bool)
        and valid_name
        and synthetic(resource)
    )


def validate_document(resource: dict) -> bool:
    content = resource.get("content")
    if not isinstance(content, list) or not content:
        return False
    attachment = content[0].get("attachment")
    subject = resource.get("subject")
    valid_subject = (
        isinstance(subject, dict)
        and isinstance(subject.get("reference"), str)
        and subject["reference"].startswith("Patient/")
    )
    if not isinstance(attachment, dict):
        return False
    try:
        data = base64.b64decode(attachment.get("data", ""), validate=True)
        digest = base64.b64decode(attachment.get("hash", ""), validate=True)
    except (ValueError, TypeError):
        return False
    return (
        resource.get("resourceType") == "DocumentReference"
        and isinstance(resource.get("id"), str)
        and resource.get("status") == "current"
        and valid_subject
        and isinstance(resource.get("date"), str)
        and attachment.get("contentType") in {"application/pdf", "text/plain", "image/png"}
        and isinstance(attachment.get("title"), str)
        and attachment.get("size") == len(data)
        and digest == hashlib.sha256(data).digest()
        and isinstance(attachment.get("data"), str)
        and synthetic(resource)
    )


def validate_medication(resource: dict) -> bool:
    medication = resource.get("medicationCodeableConcept")
    subject = resource.get("subject")
    valid_subject = (
        isinstance(subject, dict)
        and isinstance(subject.get("reference"), str)
        and subject["reference"].startswith("Patient/")
    )
    return (
        resource.get("resourceType") == "MedicationStatement"
        and isinstance(resource.get("id"), str)
        and resource.get("status") in VALID_STATUSES
        and isinstance(medication, dict)
        and isinstance(medication.get("text"), str)
        and bool(medication["text"])
        and valid_subject
        and isinstance(resource.get("effectiveDateTime"), str)
        and isinstance(resource.get("dateAsserted"), str)
        and synthetic(resource)
    )


def validate_sprint02_patient(resource: dict) -> bool:
    birth_date = resource.get("birthDate")
    try:
        parsed_date = date.fromisoformat(birth_date)
    except (TypeError, ValueError):
        return False
    names = resource.get("name")
    telecom = resource.get("telecom", [])
    addresses = resource.get("address", [])
    return (
        resource.get("resourceType") == "Patient"
        and isinstance(resource.get("id"), str)
        and isinstance(resource.get("active"), bool)
        and isinstance(names, list)
        and bool(names)
        and any(name.get("use") == "official" and bool(name.get("text")) for name in names if isinstance(name, dict))
        and resource.get("gender") in {"male", "female", "other", "unknown"}
        and parsed_date <= date.today()
        and isinstance(telecom, list)
        and all(
            isinstance(contact, dict)
            and contact.get("system") in {"phone", "email"}
            and isinstance(contact.get("value"), str)
            and bool(contact["value"])
            and (
                contact["system"] != "phone"
                or re.fullmatch(r"^\+?[0-9 ()\-]{3,30}$", contact["value"]) is not None
            )
            for contact in telecom
        )
        and isinstance(addresses, list)
        and all(isinstance(address, dict) for address in addresses)
    )


def validate_sprint02_coverage(resource: dict) -> bool:
    beneficiary = resource.get("beneficiary")
    identifiers = resource.get("identifier")
    payors = resource.get("payor")
    extensions = resource.get("extension")
    if not isinstance(beneficiary, dict) or not isinstance(extensions, list):
        return False
    country = [
        extension.get("valueString")
        for extension in extensions
        if isinstance(extension, dict)
        and extension.get("url") == "urn:lifeledger:fhir:StructureDefinition:coverage-country"
    ]
    return (
        resource.get("resourceType") == "Coverage"
        and isinstance(resource.get("id"), str)
        and resource.get("status") in {"active", "cancelled", "draft", "entered-in-error"}
        and re.fullmatch(r"Patient/[A-Za-z0-9.-]+", beneficiary.get("reference", "")) is not None
        and isinstance(identifiers, list)
        and len(identifiers) == 1
        and identifiers[0].get("system") == "urn:lifeledger:coverage:insurance-number"
        and bool(identifiers[0].get("value"))
        and isinstance(payors, list)
        and bool(payors)
        and all(isinstance(payor, dict) and bool(payor.get("display")) and "reference" not in payor for payor in payors)
        and country == ["DE"]
        and synthetic(resource)
    )


def main() -> None:
    valid_patient = load("patient-valid.json")
    invalid_patient = load("patient-invalid.json")
    valid_document = load("documentreference-valid.json")
    invalid_document = load("documentreference-invalid.json")
    valid_medication = load("medicationstatement-valid.json")
    invalid_medication = load("medicationstatement-invalid.json")

    assert all(validate_patient(resource) for resource in valid_patient)
    assert not any(validate_patient(resource) for resource in invalid_patient)
    assert all(validate_document(resource) for resource in valid_document)
    assert not any(validate_document(resource) for resource in invalid_document)
    assert all(validate_medication(resource) for resource in valid_medication)
    assert not any(validate_medication(resource) for resource in invalid_medication)

    sprint02_valid = {
        kind: json.loads((SPRINT02_FIXTURES / f"{kind}.json").read_text(encoding="utf-8"))
        for kind in ("patient", "coverage", "documentreference", "medicationstatement")
    }
    sprint02_invalid = {
        kind: json.loads((INVALID_SPRINT02_FIXTURES / f"{kind}.json").read_text(encoding="utf-8"))
        for kind in sprint02_valid
    }
    validators = {
        "patient": validate_sprint02_patient,
        "coverage": validate_sprint02_coverage,
        "documentreference": validate_document,
        "medicationstatement": validate_medication,
    }
    for kind, validate in validators.items():
        assert validate(sprint02_valid[kind]), f"invalid Sprint-02 valid fixture: {kind}"
        assert not validate(sprint02_invalid[kind]), f"accepted Sprint-02 invalid fixture: {kind}"
    print("FHIR fixtures: 30 legacy vectors and 4 Sprint-02 valid/invalid pairs validated")


if __name__ == "__main__":
    main()
