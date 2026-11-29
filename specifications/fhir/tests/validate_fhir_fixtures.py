"""Basic structural validation for the synthetic FHIR fixture foundation."""

import base64
import hashlib
import json
from pathlib import Path


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"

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
        and digest == hashlib.sha1(data).digest()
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
    print("FHIR fixture foundation: 30 valid and 30 invalid vectors validated")


if __name__ == "__main__":
    main()
