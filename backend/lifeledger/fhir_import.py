"""Bounded FHIR R4 import parsing and normalization for the offline MVP."""

from __future__ import annotations

import base64
import hashlib
import json
import re
from datetime import date, datetime
from typing import Any


SUPPORTED_TYPES = {
    "Patient",
    "Coverage",
    "MedicationStatement",
    "DocumentReference",
}
MAX_IMPORT_BYTES = 20 * 1024 * 1024
MAX_RESOURCES = 500
MAX_DOCUMENT_BYTES = 10 * 1024 * 1024
SYNTHETIC_EXTENSION = "urn:lifeledger:synthetic-data"
COUNTRY_EXTENSION = "urn:lifeledger:fhir:StructureDefinition:coverage-country"
INSURANCE_NUMBER_SYSTEM = "urn:lifeledger:coverage:insurance-number"
PATIENT_PROFILE = "urn:lifeledger:fhir:StructureDefinition:core-patient|1.0.0"
COVERAGE_PROFILE = "urn:lifeledger:fhir:StructureDefinition:core-coverage|1.0.0"
PHONE_PATTERN = re.compile(r"^\+?[0-9 ()\-]{3,30}$")


class ImportProblem(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def parse_document(content: str) -> tuple[list[dict[str, Any]], str, int]:
    try:
        content_size = len(content.encode("utf-8"))
    except UnicodeEncodeError as exc:
        raise ImportProblem("invalid_json", "FHIR import contains invalid Unicode.") from exc
    if content_size > MAX_IMPORT_BYTES:
        raise ImportProblem("import_too_large", "FHIR import file exceeds 20 MiB.")

    def reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result = {}
        for key, value in pairs:
            if key in result:
                raise ImportProblem("duplicate_json_key", "FHIR import contains duplicate JSON keys.")
            result[key] = value
        return result

    def reject_nonstandard_constant(value: str) -> None:
        raise ImportProblem("invalid_json", f"FHIR import contains invalid JSON constant {value}.")

    try:
        document = json.loads(
            content,
            object_pairs_hook=reject_duplicate_keys,
            parse_constant=reject_nonstandard_constant,
        )
    except ImportProblem:
        raise
    except (json.JSONDecodeError, RecursionError) as exc:
        raise ImportProblem("invalid_json", "FHIR import is not valid JSON.") from exc
    if not isinstance(document, dict):
        raise ImportProblem("invalid_fhir_document", "FHIR document must be an object.")
    full_url_targets: dict[str, str] = {}
    if document.get("resourceType") == "Bundle":
        if document.get("type") not in {
            "document", "message", "transaction", "transaction-response", "batch",
            "batch-response", "history", "searchset", "collection",
        }:
            raise ImportProblem("invalid_bundle_type", "FHIR Bundle type is missing or invalid.")
        entries = document.get("entry", [])
        if not isinstance(entries, list):
            raise ImportProblem("invalid_bundle", "FHIR Bundle.entry must be an array.")
        resources = []
        seen_full_urls: set[str] = set()
        seen_resource_ids: set[tuple[str, str]] = set()
        for entry in entries:
            if not isinstance(entry, dict) or not isinstance(entry.get("resource"), dict):
                raise ImportProblem("invalid_bundle_entry", "Every Bundle entry must contain a resource.")
            resource = dict(entry["resource"])
            resource["__import_original_id"] = resource.get("id")
            resource["__import_reference_id"] = resource.get("id") or f"bundle-{len(resources)}"
            if isinstance(resource.get("id"), str):
                identity = (str(resource.get("resourceType")), resource["id"])
                if identity in seen_resource_ids:
                    raise ImportProblem("duplicate_bundle_resource", "Bundle contains duplicate resource type and ID pairs.")
                seen_resource_ids.add(identity)
            full_url = entry.get("fullUrl")
            if isinstance(full_url, str):
                if full_url in seen_full_urls:
                    raise ImportProblem("duplicate_bundle_full_url", "Bundle contains duplicate entry.fullUrl values.")
                seen_full_urls.add(full_url)
            if isinstance(full_url, str) and resource.get("resourceType") == "Patient":
                full_url_targets[full_url] = f"Patient/{resource['__import_reference_id']}"
            resources.append(resource)
        identifier = document.get("identifier")
        bundle_marker = isinstance(identifier, dict) and identifier.get("system") == "urn:lifeledger:export"
    elif isinstance(document.get("resourceType"), str):
        resource = dict(document)
        resource["__import_original_id"] = resource.get("id")
        resource["__import_reference_id"] = resource.get("id")
        resources = [resource]
        bundle_marker = False
    else:
        raise ImportProblem("invalid_fhir_document", "Expected a FHIR Bundle or resource.")
    for resource in resources:
        for field in ("subject", "beneficiary"):
            reference = resource.get(field)
            if not isinstance(reference, dict) or not isinstance(reference.get("reference"), str):
                continue
            target = full_url_targets.get(reference["reference"])
            if target:
                resource[field] = {**reference, "reference": target}
    if len(resources) > MAX_RESOURCES:
        raise ImportProblem("too_many_resources", "FHIR import exceeds the 500 resource limit.")
    source_is_lifeledger = bundle_marker or any(
        isinstance(resource.get("meta"), dict)
        and isinstance(resource["meta"].get("profile"), list)
        and any(
            isinstance(profile, str) and profile.startswith("urn:lifeledger:fhir:")
            for profile in resource["meta"]["profile"]
        )
        for resource in resources
    )
    unsupported = sum(
        resource.get("resourceType") not in SUPPORTED_TYPES for resource in resources
    )
    return resources, "LIFELEDGER_EXPORT" if source_is_lifeledger else "EXTERNAL_FHIR_FILE", unsupported


def _validate_extensions(resource: dict[str, Any], warnings: list[str]) -> list[dict[str, Any]]:
    extensions = resource.get("extension", [])
    if not isinstance(extensions, list):
        raise ImportProblem("invalid_extension", "FHIR extension must be an array.")
    retained = []
    for extension in extensions:
        if not isinstance(extension, dict) or not isinstance(extension.get("url"), str):
            raise ImportProblem("invalid_extension", "FHIR extension requires a URL.")
        if extension["url"] == SYNTHETIC_EXTENSION and extension.get("valueBoolean") is True:
            continue
        retained.append(extension)
        warnings.append("Unknown or unsupported extension was preserved.")
    return retained


def _patient_name(resource: dict[str, Any]) -> tuple[str, list[str]]:
    names = resource.get("name")
    if not isinstance(names, list) or not names:
        raise ImportProblem("invalid_patient_name", "Patient.name is required.")
    normalized = []
    for name in names:
        if not isinstance(name, dict):
            raise ImportProblem("invalid_patient_name", "Patient.name entries must be objects.")
        text = name.get("text")
        if not isinstance(text, str) or not text.strip():
            pieces = name.get("given", [])
            family = name.get("family")
            if not isinstance(pieces, list) or any(not isinstance(item, str) for item in pieces):
                raise ImportProblem("invalid_patient_name", "Patient.name.given must be strings.")
            text = " ".join([*pieces, *([family] if isinstance(family, str) else [])]).strip()
        if not text:
            continue
        normalized.append((name.get("use"), text))
    current = next((name for use, name in normalized if use == "official"), None)
    current = current or next((name for _, name in normalized), None)
    if not current:
        raise ImportProblem("invalid_patient_name", "Patient requires at least one usable name.")
    previous = [name for use, name in normalized if use == "old"]
    return current[:200], previous


def normalize_resource(resource: dict[str, Any]) -> tuple[str, dict[str, Any], str | None, list[str]]:
    resource_type = resource.get("resourceType")
    if resource_type not in SUPPORTED_TYPES:
        raise ImportProblem("unsupported_resource", "Resource type is not supported.")
    original_id = resource.get("__import_original_id", resource.get("id"))
    if original_id is not None and (not isinstance(original_id, str) or not re.fullmatch(r"[A-Za-z0-9.-]{1,64}", original_id)):
        raise ImportProblem("invalid_resource_id", "FHIR resource id is invalid.")
    warnings: list[str] = []
    if resource_type == "Patient":
        name, previous = _patient_name(resource)
        source_names = resource.get("name", [])
        if any(
            isinstance(item, dict)
            and (
                set(item) - {"use", "text", "given", "family"}
                or not isinstance(item.get("use"), str)
                or item.get("use") not in {"official", "old"}
            )
            for item in source_names
        ):
            warnings.append("Unsupported Patient.name fields or name uses were reduced to current and previous names.")
        birth = resource.get("birthDate")
        if not isinstance(birth, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", birth):
            raise ImportProblem("invalid_birth_date", "Patient.birthDate must use YYYY-MM-DD.")
        try:
            parsed_birth = date.fromisoformat(birth)
        except ValueError as exc:
            raise ImportProblem("invalid_birth_date", "Patient.birthDate is invalid.") from exc
        if parsed_birth is None or parsed_birth > date.today():
            raise ImportProblem("invalid_birth_date", "Patient.birthDate is required and cannot be in the future.")
        gender = resource.get("gender")
        if not isinstance(gender, str) or gender not in {"male", "female", "other", "unknown"}:
            raise ImportProblem("invalid_gender", "Patient.gender is missing or invalid.")
        if "active" in resource and not isinstance(resource["active"], bool):
            raise ImportProblem("invalid_patient_active", "Patient.active must be a boolean.")
        telecom = resource.get("telecom", [])
        addresses = resource.get("address", [])
        if not isinstance(telecom, list) or not isinstance(addresses, list):
            raise ImportProblem("invalid_patient_contact", "Patient.telecom and address must be arrays.")
        normalized_contacts = []
        for contact in telecom:
            if not isinstance(contact, dict) or contact.get("system") not in {"phone", "mobile", "email"}:
                warnings.append("Unsupported Patient.telecom entry was skipped.")
                continue
            value = contact.get("value")
            use = contact.get("use")
            if not isinstance(value, str) or not value.strip() or (use is not None and not isinstance(use, str)):
                raise ImportProblem("invalid_patient_contact", "Patient.telecom entry is invalid.")
            system = "phone" if contact["system"] == "mobile" else contact["system"]
            if contact["system"] == "mobile":
                use = use or "mobile"
                warnings.append("Patient.telecom.system mobile was mapped to phone with use mobile.")
            if use is not None and use not in {"home", "work", "mobile"}:
                warnings.append("Unsupported Patient.telecom.use was omitted.")
                use = None
            if system == "phone" and not PHONE_PATTERN.fullmatch(value):
                raise ImportProblem("invalid_phone_number", "Patient phone number is invalid.")
            normalized_contacts.append({key: value for key, value in {
                "system": system, "value": value, "use": use
            }.items() if value is not None})
            if set(contact) - {"system", "value", "use"}:
                warnings.append("Unsupported Patient.telecom fields were skipped.")
        normalized_addresses = []
        for address in addresses:
            if not isinstance(address, dict):
                raise ImportProblem("invalid_address", "Patient.address entries must be objects.")
            lines = address.get("line", [])
            if not isinstance(lines, list) or any(not isinstance(line, str) for line in lines):
                raise ImportProblem("invalid_address", "Patient.address.line must be strings.")
            if any(
                address.get(field) is not None and not isinstance(address[field], str)
                for field in ("city", "postalCode", "country")
            ):
                raise ImportProblem("invalid_address", "Patient.address city, postalCode and country must be strings.")
            normalized_addresses.append({
                key: value for key, value in {
                    "line": lines or None,
                    "city": address.get("city"),
                    "postalCode": address.get("postalCode"),
                    "country": address.get("country"),
                }.items() if value is not None
            })
            if set(address) - {"line", "city", "postalCode", "country"}:
                warnings.append("Unsupported Patient.address fields were skipped.")
        retained_extensions = _validate_extensions(resource, warnings)
        profile = resource.get("meta", {}).get("profile", []) if isinstance(resource.get("meta"), dict) else []
        normalized = {
            "resourceType": "Patient",
            "id": resource.get("id"),
            "meta": {"profile": [*([p for p in profile if isinstance(p, str) and p.startswith("http")]), PATIENT_PROFILE]},
            "active": resource.get("active", True) is not False,
            "name": [
                {"use": "official", "text": name},
                *({"use": "old", "text": old} for old in previous),
            ],
            "birthDate": parsed_birth.isoformat(),
            "gender": gender,
            "telecom": normalized_contacts,
            "address": normalized_addresses,
            "extension": [*retained_extensions, {"url": SYNTHETIC_EXTENSION, "valueBoolean": True}],
        }
    elif resource_type == "Coverage":
        status_value = resource.get("status")
        beneficiary = resource.get("beneficiary")
        if not isinstance(status_value, str) or status_value not in {"active", "cancelled", "draft", "entered-in-error"}:
            raise ImportProblem("invalid_coverage_status", "Coverage.status is invalid.")
        reference = beneficiary.get("reference") if isinstance(beneficiary, dict) else None
        if not isinstance(reference, str):
            raise ImportProblem("missing_patient", "Coverage.beneficiary must reference a Patient.")
        match = re.fullmatch(r"Patient/([A-Za-z0-9.-]{1,64})", reference or "")
        if not match:
            raise ImportProblem("missing_patient", "Coverage.beneficiary must reference a Patient.")
        payors = resource.get("payor", [])
        if not isinstance(payors, list):
            raise ImportProblem("invalid_coverage_payor", "Coverage.payor must be an array.")
        if not payors:
            warnings.append("Coverage.payor is absent; the resource cannot claim the local Coverage profile.")
        if any(not isinstance(payor, dict) for payor in payors):
            raise ImportProblem("invalid_coverage_payor", "Coverage.payor entries must be objects.")
        identifiers = resource.get("identifier", [])
        if not isinstance(identifiers, list) or any(
            not isinstance(identifier, dict)
            or not isinstance(identifier.get("system"), str)
            or not isinstance(identifier.get("value"), str)
            or not identifier["value"].strip()
            for identifier in identifiers
        ):
            raise ImportProblem("invalid_coverage_identifier", "Coverage.identifier entries must contain a system and value.")
        if not identifiers:
            warnings.append("Coverage.identifier is absent; the resource cannot be matched by identifier.")
        extension = _validate_extensions(resource, warnings)
        countries = [item.get("valueString") for item in extension if item.get("url") == COUNTRY_EXTENSION]
        if len(countries) > 1 or (countries and (
            not isinstance(countries[0], str) or not re.fullmatch(r"[A-Z]{2}", countries[0])
        )):
            raise ImportProblem("invalid_coverage_country", "Coverage country extension must contain an ISO alpha-2 code.")
        if not countries:
            warnings.append("Coverage has no VitaFabric country extension; the external FHIR resource was retained without a local coverage profile claim.")
        payors = []
        for payor in resource.get("payor", []):
            if not isinstance(payor, dict):
                raise ImportProblem("invalid_coverage_payor", "Coverage.payor entries must be objects.")
            display = payor.get("display")
            if not isinstance(display, str) or not display.strip():
                display = payor.get("reference")
                if not isinstance(display, str) or not display.strip():
                    raise ImportProblem("invalid_coverage_payor", "Coverage.payor requires a display or reference.")
                warnings.append("Coverage.payor reference was retained as its display because the referenced resource is not imported.")
            payors.append({"display": display})
        normalized = {
            "resourceType": "Coverage",
            "id": resource.get("id"),
            "status": status_value,
            "identifier": identifiers,
            "beneficiary": {"reference": reference},
            "payor": payors,
            "extension": [*extension, {"url": SYNTHETIC_EXTENSION, "valueBoolean": True}],
        }
        for key in ("relationship", "type", "class", "period", "meta"):
            if key in resource:
                normalized[key] = resource[key]
        meta = normalized.get("meta")
        if not isinstance(meta, dict):
            meta = {}
            normalized["meta"] = meta
        profiles = meta.setdefault("profile", [])
        if not isinstance(profiles, list):
            raise ImportProblem("invalid_profile", "Coverage.meta.profile must be an array.")
        if countries and payors and len(identifiers) == 1 and identifiers[0].get("system") == INSURANCE_NUMBER_SYSTEM:
            if COVERAGE_PROFILE not in profiles:
                profiles.append(COVERAGE_PROFILE)
        else:
            profiles[:] = [profile for profile in profiles if profile != COVERAGE_PROFILE]
            if identifiers and identifiers[0].get("system") != INSURANCE_NUMBER_SYSTEM:
                warnings.append("External Coverage.identifier was preserved without claiming the local Coverage profile.")
    elif resource_type == "MedicationStatement":
        status_value = resource.get("status")
        subject = resource.get("subject")
        reference = subject.get("reference") if isinstance(subject, dict) else None
        if not isinstance(reference, str):
            raise ImportProblem("missing_patient", "MedicationStatement.subject must reference a Patient.")
        match = re.fullmatch(r"Patient/([A-Za-z0-9.-]{1,64})", reference or "")
        medication = resource.get("medicationCodeableConcept")
        if isinstance(medication, dict) and not medication.get("text"):
            codings = medication.get("coding", [])
            if not isinstance(codings, list):
                raise ImportProblem("invalid_medication", "Medication coding must be an array.")
            display = next(
                (item.get("display") for item in codings if isinstance(item, dict) and item.get("display")),
                None,
            )
            display = display or next(
                (item.get("code") for item in codings if isinstance(item, dict) and item.get("code")),
                None,
            )
            if display:
                medication = {"text": display}
        effective = resource.get("effectiveDateTime")
        if effective is None and isinstance(resource.get("effectivePeriod"), dict):
            period = resource["effectivePeriod"]
            effective = period.get("start") or period.get("end")
            if effective:
                warnings.append("MedicationStatement.effectivePeriod was reduced to one boundary date.")
        if effective is None and isinstance(resource.get("medicationReference"), dict):
            medication_reference = resource["medicationReference"]
            display = medication_reference.get("display") or medication_reference.get("reference")
            if isinstance(display, str) and display.strip():
                medication = {"text": display}
                warnings.append("MedicationStatement.medicationReference was reduced to its display text.")
        if not match:
            raise ImportProblem("missing_patient", "MedicationStatement.subject must reference a Patient.")
        if not isinstance(status_value, str) or status_value not in {"active", "completed", "not-taken", "on-hold", "stopped", "unknown", "entered-in-error"}:
            raise ImportProblem("invalid_medication_status", "MedicationStatement.status is invalid.")
        if not isinstance(medication, dict) or not isinstance(medication.get("text"), str) or not medication["text"].strip():
            raise ImportProblem("invalid_medication", "MedicationStatement requires medicationCodeableConcept.text.")
        try:
            datetime.fromisoformat(effective.replace("Z", "+00:00"))
        except (ValueError, AttributeError) as exc:
            raise ImportProblem("invalid_effective_date", "MedicationStatement.effectiveDateTime must be a valid date-time.") from exc
        asserted = resource.get("dateAsserted")
        if asserted is not None:
            if not isinstance(asserted, str):
                raise ImportProblem("invalid_date_asserted", "MedicationStatement.dateAsserted must be a date-time string.")
            try:
                datetime.fromisoformat(asserted.replace("Z", "+00:00"))
            except ValueError as exc:
                raise ImportProblem("invalid_date_asserted", "MedicationStatement.dateAsserted is invalid.") from exc
        normalized = {
            key: resource[key] for key in (
                "resourceType", "id", "status", "medicationCodeableConcept", "subject",
                "effectiveDateTime", "dateAsserted", "identifier",
            ) if key in resource
        }
        normalized["medicationCodeableConcept"] = medication
        if effective is not None:
            normalized["effectiveDateTime"] = effective
        normalized["extension"] = [*_validate_extensions(resource, warnings), {"url": SYNTHETIC_EXTENSION, "valueBoolean": True}]
    else:
        status_value = resource.get("status")
        subject = resource.get("subject")
        reference = subject.get("reference") if isinstance(subject, dict) else None
        if not isinstance(reference, str):
            raise ImportProblem("missing_patient", "DocumentReference.subject must reference a Patient.")
        match = re.fullmatch(r"Patient/([A-Za-z0-9.-]{1,64})", reference or "")
        content = resource.get("content")
        if not match:
            raise ImportProblem("missing_patient", "DocumentReference.subject must reference a Patient.")
        if (
            not isinstance(status_value, str)
            or status_value not in {"current", "superseded", "entered-in-error"}
            or not isinstance(content, list)
            or not content
        ):
            raise ImportProblem("invalid_document_reference", "DocumentReference.status and content are required.")
        source_content = content[0].get("attachment") if isinstance(content[0], dict) else None
        if not isinstance(source_content, dict):
            raise ImportProblem("invalid_attachment", "DocumentReference.content[0].attachment is required.")
        content_type = source_content.get("contentType")
        if content_type is not None and not isinstance(content_type, str):
            raise ImportProblem("invalid_attachment", "DocumentReference attachment contentType must be a string.")
        title = source_content.get("title") or "Imported document"
        if not isinstance(title, str):
            raise ImportProblem("invalid_attachment", "DocumentReference attachment title must be a string.")
        attachment = {key: value for key, value in source_content.items()
                      if key in {"contentType", "url", "hash"}}
        attachment["title"] = title[:200]
        if isinstance(source_content.get("data"), str):
            try:
                data = base64.b64decode(source_content["data"], validate=True)
            except (ValueError, base64.binascii.Error) as exc:
                raise ImportProblem("invalid_attachment", "DocumentReference attachment data is invalid base64.") from exc
            if not data or len(data) > MAX_DOCUMENT_BYTES:
                raise ImportProblem("attachment_size_out_of_range", "DocumentReference attachment is empty or too large.")
            if content_type == "application/pdf" and not data.startswith(b"%PDF-"):
                raise ImportProblem("invalid_attachment", "PDF attachment signature is invalid.")
            if content_type == "image/png" and not data.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ImportProblem("invalid_attachment", "PNG attachment signature is invalid.")
            if content_type == "text/plain":
                try:
                    data.decode("utf-8")
                except UnicodeDecodeError as exc:
                    raise ImportProblem("invalid_attachment", "Text attachment is not UTF-8.") from exc
            hash_value = base64.b64encode(hashlib.sha256(data).digest()).decode()
            source_hash = source_content.get("hash")
            if source_hash and source_hash != hash_value:
                warnings.append("Attachment hash differs from local SHA-256; local hash was recalculated.")
            if content_type not in {"application/pdf", "text/plain", "image/png"}:
                warnings.append("Attachment was retained but its content type is not supported by the local viewer.")
            source_size = source_content.get("size")
            if source_size is not None and source_size != len(data):
                warnings.append("Attachment size did not match its data; the local size was recorded.")
            attachment.update({
                "size": len(data),
                "hash": hash_value,
                "data": base64.b64encode(data).decode(),
            })
        elif isinstance(source_content.get("url"), str) and source_content["url"].strip():
            if source_content["url"].startswith("urn:lifeledger:blob:"):
                raise ImportProblem("invalid_attachment", "Local blob references cannot be imported.")
            if "size" in source_content and (
                not isinstance(source_content["size"], int) or source_content["size"] < 0
            ):
                raise ImportProblem("invalid_attachment", "DocumentReference attachment size is invalid.")
            if "size" in source_content:
                attachment["size"] = source_content["size"]
            warnings.append("Remote attachment was not downloaded; the reference is preserved and unavailable offline.")
        else:
            raise ImportProblem("unsupported_attachment", "DocumentReference attachment must contain inline data or a URL.")
        if set(source_content) - {"contentType", "url", "hash", "title", "size", "data"}:
            warnings.append("Unsupported DocumentReference attachment fields were skipped.")
        document_date = resource.get("date")
        if document_date is not None:
            if not isinstance(document_date, str):
                raise ImportProblem("invalid_document_reference", "DocumentReference.date must be a date-time string.")
            try:
                datetime.fromisoformat(document_date.replace("Z", "+00:00"))
            except ValueError as exc:
                raise ImportProblem("invalid_document_reference", "DocumentReference.date is invalid.") from exc
        normalized = {
            "resourceType": "DocumentReference",
            "id": original_id,
            "status": status_value,
            "subject": {"reference": reference},
            **({"date": document_date} if document_date is not None else {}),
            "content": [{"attachment": attachment}],
            "extension": [*_validate_extensions(resource, warnings), {"url": SYNTHETIC_EXTENSION, "valueBoolean": True}],
        }
    imported_top_level = set(normalized) | {
        "__import_original_id", "__import_reference_id",
    }
    skipped = set(resource) - imported_top_level - {"resourceType", "id"}
    if skipped:
        warnings.append(f"Unsupported resource fields were skipped: {', '.join(sorted(skipped))}.")
    if resource_type == "DocumentReference" and len(resource.get("content", [])) > 1:
        warnings.append("Additional DocumentReference.content attachments were skipped.")
    return resource_type, normalized, original_id, warnings


def import_source_hash(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()

