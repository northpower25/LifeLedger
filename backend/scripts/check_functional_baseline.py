#!/usr/bin/env python3
"""Check the checked-in API contract and deterministic baseline artifacts."""

from __future__ import annotations

import hashlib
import json
import re
import ast
import base64
import uuid
from datetime import date, datetime
from pathlib import Path
from typing import Any

import yaml


REPOSITORY = Path(__file__).resolve().parents[2]
OPENAPI_PATH = REPOSITORY / "docs/implementation/openapi.json"
OPENAPI_YAML_PATH = REPOSITORY / "docs/implementation/openapi.yaml"
FRONTEND_SOURCE = REPOSITORY / "frontend-desktop/src"
FIXTURE_ROOT = (
    REPOSITORY / "backend/tests/fixtures/functional-baseline/v1"
)
REQUIREMENTS_PATH = FIXTURE_ROOT / "requirements.json"

REQUIRED_OPERATIONS = {
    "/api/v1/owner/status": {"get"},
    "/api/v1/owner/unlock": {"post"},
    "/api/v1/owner/lock": {"post"},
    "/api/v1/patients": {"get", "post"},
    "/api/v1/patients/{patient_id}": {"get", "put", "delete"},
    "/api/v1/patients/{patient_id}/timeline": {"get"},
    "/api/v1/coverages": {"get", "post"},
    "/api/v1/patients/{patient_id}/documents": {"get", "post"},
    "/api/v1/patients/{patient_id}/medication-statements": {"get", "post"},
    "/api/v1/import/fhir/preview": {"post"},
    "/api/v1/import/fhir/commit": {"post"},
    "/api/v1/export/fhir": {"get"},
    "/api/v1/backup": {"post"},
    "/api/v1/backup/validate": {"post"},
    "/api/v1/backup/restore": {"post"},
    "/api/v1/backup/replace": {"post"},
    "/api/v1/backup/recover": {"post"},
    "/api/v1/nostr/pairing/offer": {"post"},
    "/api/v1/nostr/pairing/accept": {"post"},
    "/api/v1/nostr/sync/enable": {"post"},
    "/api/v1/nostr/sync/run": {"post"},
}

FIXTURE_SHA256 = {
    "patient.json": "62877811c188adf28a0d794d1e71a94c0acc92870631b1ee55a433322703e000",
    "coverage.json": "b9598fd588dc0fd2cfc37d8dad173f26b3f640c3c884e5354e2e4539201b5d0b",
    "medication-statement.json": "220c57bcb4b9601a9e50ff80274367b4d83fc4c4d237acdeddbba00667561b0f",
    "document-reference.json": "1f803ecbef01a456154a2ddf7ca6574f1fd4b2e52bb9994908b43a149c92d7f6",
    "sync-event.json": "466cba9bd995702e87159c0fd76312c01de0f662fe446209fecc0998f14a5d1e",
}

OPENAPI_CANONICAL_SHA256 = (
    "ef0178e2362e3cf88ade35d89c1979382b75cacb8b4b2b9aa5accdd561532ee2"
)

PUBLIC_REQUIRED_OPERATIONS = {
    ("/api/v1/owner/status", "get"),
    ("/api/v1/owner/unlock", "post"),
    ("/api/v1/backup/recover", "post"),
}

REQUIRED_SECURITY_OPERATIONS = {
    path
    for path in REQUIRED_OPERATIONS
    if path not in {path for path, _ in PUBLIC_REQUIRED_OPERATIONS}
}

API_CALL = re.compile(
    r'\bapi(?:<[^>]+>)?\(\s*(?P<quote>["`])(?P<path>/[^"`]*)',
    re.MULTILINE,
)
API_DYNAMIC_CALL = re.compile(
    r'\bapi(?:<[^>]+>)?\(\s*(?!["`])',
    re.MULTILINE,
)


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def canonical_sha256(value: Any) -> str:
    serialized = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(serialized).hexdigest()


def _contract_paths(openapi: dict[str, Any]) -> dict[str, set[str]]:
    return {
        path: set(operations).intersection({"get", "post", "put", "delete"})
        for path, operations in openapi["paths"].items()
    }


def _normalise_template(path: str) -> str:
    path = path.split("?", 1)[0]
    path = re.sub(r"\$\{[^}]+\}", "{parameter}", path)
    return f"/api/v1{path}"


def _matches_contract_path(candidate: str, contract_paths: set[str]) -> bool:
    if candidate in contract_paths:
        return True
    candidate_parts = candidate.split("/")
    for contract_path in contract_paths:
        contract_parts = contract_path.split("/")
        if len(candidate_parts) != len(contract_parts):
            continue
        if all(
            candidate == existing
            or (candidate == "{parameter}" and existing.startswith("{"))
            for candidate, existing in zip(candidate_parts, contract_parts)
        ):
            return True
    return False


def _call_expression(text: str, start: int) -> str:
    opening = text.find("(", start)
    if opening < 0:
        return ""
    depth = 0
    quote: str | None = None
    escaped = False
    for index in range(opening, len(text)):
        char = text[index]
        if quote is not None:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            continue
        if char in {"'", '"', "`"}:
            quote = char
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return text[start : index + 1]
    return text[start:]


def _frontend_method(call: str) -> str:
    method = re.search(
        r'\bmethod\s*:\s*["\'](GET|POST|PUT|DELETE)["\']',
        call,
        re.IGNORECASE,
    )
    return method.group(1).upper() if method else "GET"


def check_contract(openapi: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if openapi.get("openapi") != "3.1.0":
        errors.append(f"unexpected OpenAPI version: {openapi.get('openapi')}")
    if openapi.get("info", {}).get("version") != "1.0.0":
        errors.append(
            f"unexpected API version: {openapi.get('info', {}).get('version')}"
        )
    paths = _contract_paths(openapi)
    for path, required_methods in REQUIRED_OPERATIONS.items():
        operations = paths.get(path)
        if operations is None:
            errors.append(f"missing OpenAPI path: {path}")
            continue
        missing = required_methods - operations
        if missing:
            errors.append(f"missing operations for {path}: {sorted(missing)}")

    operation_ids: dict[str, list[str]] = {}
    for path, operations in openapi.get("paths", {}).items():
        for method, operation in operations.items():
            if method not in {"get", "post", "put", "delete"}:
                continue
            operation_id = operation.get("operationId")
            if operation_id:
                operation_ids.setdefault(operation_id, []).append(
                    f"{method.upper()} {path}"
                )
    for operation_id, locations in operation_ids.items():
        if len(locations) > 1:
            errors.append(
                f"duplicate operationId {operation_id}: {sorted(locations)}"
            )

    security_schemes = openapi.get("components", {}).get("securitySchemes", {})
    bearer_scheme = security_schemes.get("HTTPBearer")
    if (
        bearer_scheme is None
        or bearer_scheme.get("type") != "http"
        or bearer_scheme.get("scheme") != "bearer"
    ):
        errors.append("HTTPBearer must be an HTTP bearer security scheme")
    for path in REQUIRED_SECURITY_OPERATIONS:
        for method in REQUIRED_OPERATIONS[path]:
            if (path, method) in PUBLIC_REQUIRED_OPERATIONS:
                continue
            operation = openapi["paths"].get(path, {}).get(method, {})
            if operation.get("security") != [{"HTTPBearer": []}]:
                errors.append(f"{method.upper()} {path} is not bearer-protected")
    global_security = openapi.get("security")
    for path, method in PUBLIC_REQUIRED_OPERATIONS:
        operation = openapi.get("paths", {}).get(path, {}).get(method)
        if operation is None:
            errors.append(f"missing public operation: {method.upper()} {path}")
            continue
        if global_security and operation.get("security") != []:
            errors.append(
                f"{method.upper()} {path} needs an explicit public override"
            )
        elif not global_security and operation.get("security") is not None:
            errors.append(
                f"{method.upper()} {path} must remain unauthenticated"
            )
    return errors


def check_openapi_fingerprint(openapi: dict[str, Any]) -> list[str]:
    actual = canonical_sha256(openapi)
    if actual != OPENAPI_CANONICAL_SHA256:
        return [
            "OpenAPI canonical fingerprint changed: "
            f"expected {OPENAPI_CANONICAL_SHA256}, got {actual}"
        ]
    return []


def check_openapi_pair(openapi: dict[str, Any]) -> list[str]:
    yaml_contract = yaml.safe_load(OPENAPI_YAML_PATH.read_text(encoding="utf-8"))
    if yaml_contract != openapi:
        return ["OpenAPI JSON and YAML artifacts differ"]
    return []


def check_frontend_paths(openapi: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    operations = _contract_paths(openapi)
    found: set[str] = set()
    for source in FRONTEND_SOURCE.rglob("*"):
        if source.suffix not in {".ts", ".tsx"}:
            continue
        text = source.read_text(encoding="utf-8")
        for match in API_CALL.finditer(text):
            raw_path = match.group("path")
            if "${path}" in raw_path or "${kind" in raw_path:
                continue
            path = _normalise_template(raw_path)
            found.add(path)
            if not _matches_contract_path(path, set(operations)):
                errors.append(f"{source.relative_to(REPOSITORY)}: missing path {path}")
                continue
            method = _frontend_method(_call_expression(text, match.start())).lower()
            matching_path = next(
                (
                    contract_path
                    for contract_path in operations
                    if _matches_contract_path(path, {contract_path})
                ),
                None,
            )
            if matching_path is not None and method not in operations[matching_path]:
                errors.append(
                    f"{source.relative_to(REPOSITORY)}: "
                    f"{method.upper()} {path} is missing from the OpenAPI contract"
                )
    if not found:
        errors.append("no frontend API calls found")
    return errors


def unresolved_frontend_calls() -> list[str]:
    unresolved: list[str] = []
    for source in FRONTEND_SOURCE.rglob("*"):
        if source.suffix not in {".ts", ".tsx"} or source.name == "api.ts":
            continue
        text = source.read_text(encoding="utf-8")
        for match in API_CALL.finditer(text):
            raw_path = match.group("path")
            if "${path}" in raw_path or "${kind" in raw_path:
                unresolved.append(
                    f"{source.relative_to(REPOSITORY)}: dynamic path beginning {raw_path}"
                )
        for _ in API_DYNAMIC_CALL.finditer(text):
            unresolved.append(
                f"{source.relative_to(REPOSITORY)}: non-literal API path expression"
            )
    return unresolved


def check_fixtures() -> list[str]:
    requirements = _load_json(REQUIREMENTS_PATH)
    errors = check_requirements(requirements["requirements"])
    for fixture in sorted(FIXTURE_ROOT.glob("*.json")):
        if fixture.name != "requirements.json":
            expected_hash = FIXTURE_SHA256.get(fixture.name)
            if expected_hash is None:
                errors.append(f"{fixture.name}: missing fixed SHA-256")
            else:
                errors.extend(check_fixture_sha256(fixture, expected_hash))
            try:
                validate_fixture(fixture.stem, _load_json(fixture))
            except (TypeError, ValueError) as error:
                errors.append(f"{fixture.name}: {error}")
    return errors


def check_requirements(entries: list[dict[str, Any]]) -> list[str]:
    errors: list[str] = []
    ids = [entry["id"] for entry in entries]
    expected = {
        *(f"BASE-{number:03}" for number in range(1, 14)),
        *(f"PRES-{number:03}" for number in range(1, 21)),
    }
    if len(ids) != len(set(ids)):
        errors.append("duplicate requirement ids")
    if set(ids) != expected:
        errors.append(
            f"requirement ids differ: missing={sorted(expected - set(ids))}, "
            f"unexpected={sorted(set(ids) - expected)}"
        )
    for entry in entries:
        required_fields = {
            "function",
            "implementation_paths",
            "existing_tests",
            "new_test_or_gap",
            "test_levels",
            "domain_owner",
            "runtime",
            "result",
            "blocker",
            "preservation_gate",
        }
        missing_fields = required_fields - entry.keys()
        if missing_fields:
            errors.append(
                f"{entry.get('id', '<missing>')}: missing fields "
                f"{sorted(missing_fields)}"
            )
        for key in (
            "function",
            "new_test_or_gap",
            "domain_owner",
            "runtime",
            "blocker",
            "preservation_gate",
        ):
            if key == "blocker" and entry.get("result") == "PASS":
                continue
            if not isinstance(entry.get(key), str) or not entry.get(key).strip():
                errors.append(f"{entry.get('id', '<missing>')}: empty {key}")
        if (
            not isinstance(entry.get("test_levels"), list)
            or not entry.get("test_levels")
        ):
            errors.append(f"{entry.get('id', '<missing>')}: empty test_levels")
        if entry.get("result") == "BLOCKED" and not entry.get("blocker", "").strip():
            errors.append(f"{entry.get('id', '<missing>')}: BLOCKED needs a blocker")
        if entry["result"] not in {"PASS", "FAIL", "SKIP", "BLOCKED"}:
            errors.append(f"{entry['id']}: invalid result {entry['result']}")
        for key in ("implementation_paths", "existing_tests"):
            for value in entry[key]:
                path = value.split("::", 1)[0]
                if not (REPOSITORY / path).exists():
                    errors.append(f"{entry['id']}: missing {key} path {path}")
                elif "::" in value and path.endswith(".py"):
                    test_names = python_test_names(REPOSITORY / path)
                    selector = value.split("::", 1)[1]
                    if selector not in test_names:
                        errors.append(
                            f"{entry['id']}: unknown pytest selector {value}"
                        )
        allowed_levels = {
            "documented",
            "static",
            "unit",
            "contract",
            "integration",
            "native",
            "device_e2e",
        }
        unknown_levels = set(entry.get("test_levels", [])) - allowed_levels
        if unknown_levels:
            errors.append(
                f"{entry['id']}: unknown test levels {sorted(unknown_levels)}"
            )
    return errors


def python_test_names(path: Path) -> set[str]:
    names: set[str] = set()
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name.startswith("test_"):
                names.add(node.name)
    return names


def check_fixture_sha256(path: Path, expected_sha256: str) -> list[str]:
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != expected_sha256:
        return [
            f"{path.name}: golden fixture hash changed: "
            f"expected {expected_sha256}, got {actual}"
        ]
    return []


def validate_fixture(name: str, fixture: dict[str, Any]) -> None:
    if fixture.get("synthetic") is not True:
        raise ValueError("synthetic marker must be true")
    required_fields = {
        "patient": {"current_name", "birth_date", "gender"},
        "coverage": {"resource"},
        "medication-statement": {
            "patient_id",
            "medication_text",
            "effective_datetime",
        },
        "document-reference": {
            "patient_id",
            "title",
            "content_type",
            "content_base64",
        },
        "sync-event": {
            "version",
            "stream",
            "event_id",
            "resource_id",
            "device_id",
            "device_epoch",
            "device_sequence",
            "parents",
            "operation",
            "changes",
        },
    }
    if name not in required_fields:
        raise ValueError(f"unknown fixture type: {name}")
    missing = required_fields[name] - fixture.keys()
    if missing:
        raise ValueError(f"missing fields: {sorted(missing)}")
    if name == "patient":
        date.fromisoformat(fixture["birth_date"])
        if fixture["gender"] not in {"unknown", "male", "female", "other"}:
            raise ValueError("invalid patient gender")
        if not isinstance(fixture["current_name"], str) or not fixture[
            "current_name"
        ].strip():
            raise ValueError("invalid patient name")
        if not isinstance(fixture["previous_names"], list) or not all(
            isinstance(value, str) for value in fixture["previous_names"]
        ):
            raise ValueError("invalid previous patient names")
    if name == "medication-statement":
        uuid.UUID(fixture["patient_id"])
        datetime.fromisoformat(fixture["effective_datetime"])
        if not isinstance(fixture["medication_text"], str) or not fixture[
            "medication_text"
        ].strip():
            raise ValueError("invalid medication text")
    if name == "coverage":
        resource = fixture["resource"]
        if (
            resource.get("resourceType") != "Coverage"
            or resource.get("beneficiary", {}).get("reference") is None
        ):
            raise ValueError("coverage must be FHIR-shaped and patient-linked")
        reference = resource["beneficiary"]["reference"]
        if not reference.startswith("Patient/"):
            raise ValueError("coverage beneficiary must reference a Patient")
        uuid.UUID(reference.removeprefix("Patient/"))
    if name == "document-reference":
        if fixture["content_type"] not in {"text/plain", "application/pdf", "image/png"}:
            raise ValueError("unsupported synthetic document MIME type")
        uuid.UUID(fixture["patient_id"])
        decoded = base64.b64decode(fixture["content_base64"], validate=True)
        if not decoded or len(decoded) > 1024:
            raise ValueError("document fixture content is empty or too large")
    if name == "sync-event":
        from lifeledger.causal_patient_event import canonical_event

        canonical_event(fixture)


def main() -> int:
    openapi = _load_json(OPENAPI_PATH)
    errors = [
        *check_contract(openapi),
        *check_openapi_fingerprint(openapi),
        *check_openapi_pair(openapi),
        *check_frontend_paths(openapi),
        *check_fixtures(),
    ]
    unresolved = unresolved_frontend_calls()
    for call in unresolved:
        print(f"WARNING: unresolved dynamic frontend call: {call}")
    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        return 1
    print(
        "Functional baseline artifacts are internally consistent: "
        f"{len(REQUIRED_OPERATIONS)} contract paths, "
        f"{sum(len(methods) for methods in REQUIRED_OPERATIONS.values())} operations, "
        f"{len(_load_json(REQUIREMENTS_PATH)['requirements'])} requirements; "
        f"{len(unresolved)} dynamic frontend calls require manual/runtime validation."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
