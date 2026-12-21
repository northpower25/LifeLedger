import hashlib
import copy
import json
import runpy
from pathlib import Path

import pytest


REPOSITORY = Path(__file__).resolve().parents[2]
FIXTURE_ROOT = Path(__file__).parent / "fixtures/functional-baseline/v1"
SCRIPT = REPOSITORY / "backend/scripts/check_functional_baseline.py"


def checks():
    return runpy.run_path(str(SCRIPT))


@pytest.mark.contract
def test_checked_in_api_contract_supports_frozen_client_operations():
    module = checks()
    openapi = json.loads(
        (REPOSITORY / "docs/implementation/openapi.json").read_text(encoding="utf-8")
    )
    assert module["check_contract"](openapi) == []
    assert module["check_openapi_fingerprint"](openapi) == []
    assert module["check_openapi_pair"](openapi) == []
    assert module["check_frontend_paths"](openapi) == []

    invalid_contract = copy.deepcopy(openapi)
    del invalid_contract["paths"]["/api/v1/coverages"]["post"]
    method_errors = module["check_frontend_paths"](invalid_contract)
    assert any(
        "POST /api/v1/coverages is missing from the OpenAPI contract" in error
        for error in method_errors
    )


@pytest.mark.contract
def test_requirement_matrix_is_complete_and_paths_exist():
    assert checks()["check_fixtures"]() == []


@pytest.mark.contract
def test_contract_and_security_mutations_are_detected():
    module = checks()
    openapi = json.loads(
        (REPOSITORY / "docs/implementation/openapi.json").read_text(encoding="utf-8")
    )

    missing_operation = copy.deepcopy(openapi)
    del missing_operation["paths"]["/api/v1/patients/{patient_id}"]["delete"]
    assert module["check_contract"](missing_operation)

    changed_security = copy.deepcopy(openapi)
    changed_security["paths"]["/api/v1/owner/lock"]["post"]["security"] = []
    assert any(
        "POST /api/v1/owner/lock is not bearer-protected" in error
        for error in module["check_contract"](changed_security)
    )

    changed_scheme = copy.deepcopy(openapi)
    changed_scheme["components"]["securitySchemes"]["HTTPBearer"]["scheme"] = "basic"
    assert any(
        "must be an HTTP bearer security scheme" in error
        for error in module["check_contract"](changed_scheme)
    )

    changed_model = copy.deepcopy(openapi)
    changed_model["components"]["schemas"]["PatientCreate"]["properties"]["gender"][
        "enum"
    ] = ["unknown"]
    assert module["check_openapi_fingerprint"](changed_model)
    assert module["check_openapi_pair"](changed_model)


@pytest.mark.unit
def test_synthetic_golden_fixtures_are_deterministic_and_sensitive_to_tamper():
    fixture_names = {
        "patient.json",
        "coverage.json",
        "medication-statement.json",
        "document-reference.json",
        "sync-event.json",
    }
    fixtures = {
        path.name: json.loads(path.read_text(encoding="utf-8"))
        for path in FIXTURE_ROOT.glob("*.json")
        if path.name != "requirements.json"
    }
    assert set(fixtures) == fixture_names
    expected_hashes = checks()["FIXTURE_SHA256"]
    assert {
        name: hashlib.sha256((FIXTURE_ROOT / name).read_bytes()).hexdigest()
        for name in fixture_names
    } == expected_hashes
    for fixture in fixtures.values():
        assert fixture["synthetic"] is True

    tampered = json.loads(
        (FIXTURE_ROOT / "sync-event.json").read_text(encoding="utf-8")
    )
    tampered["synthetic"] = False
    with pytest.raises(ValueError):
        from lifeledger.causal_patient_event import canonical_event

        canonical_event(tampered)


@pytest.mark.unit
def test_golden_fixture_hash_mutation_is_detected(tmp_path):
    module = checks()
    source = FIXTURE_ROOT / "patient.json"
    mutated = tmp_path / source.name
    mutated.write_text(
        source.read_text(encoding="utf-8").replace(
            "Synthetische Person Alpha", "Veränderte synthetische Person"
        ),
        encoding="utf-8",
    )
    assert module["check_fixture_sha256"](
        mutated, module["FIXTURE_SHA256"][source.name]
    )


@pytest.mark.contract
def test_requirement_matrix_rejects_missing_owner_and_unknown_test_selector():
    module = checks()
    requirements = json.loads(
        (FIXTURE_ROOT / "requirements.json").read_text(encoding="utf-8")
    )

    missing_owner = copy.deepcopy(requirements["requirements"])
    del missing_owner[0]["domain_owner"]
    assert any(
        "missing fields ['domain_owner']" in error
        for error in module["check_requirements"](missing_owner)
    )

    unknown_selector = copy.deepcopy(requirements["requirements"])
    unknown_selector[1]["existing_tests"] = [
        "backend/tests/test_api.py::test_does_not_exist"
    ]
    assert any(
        "unknown pytest selector" in error
        for error in module["check_requirements"](unknown_selector)
    )


@pytest.mark.security_negative
@pytest.mark.parametrize(
    ("fixture_name", "field", "invalid_value"),
    [
        ("patient.json", "synthetic", False),
        ("coverage.json", "synthetic", False),
        ("medication-statement.json", "synthetic", False),
        ("document-reference.json", "synthetic", False),
    ],
)
def test_synthetic_golden_fixture_rejects_missing_synthetic_marker(
    fixture_name, field, invalid_value
):
    module = checks()
    fixture = json.loads(
        (FIXTURE_ROOT / fixture_name).read_text(encoding="utf-8")
    )
    fixture[field] = invalid_value
    with pytest.raises(ValueError, match="synthetic marker"):
        module["validate_fixture"](fixture_name.removesuffix(".json"), fixture)


@pytest.mark.security_negative
@pytest.mark.parametrize(
    ("field", "invalid_value"),
    [
        ("device_sequence", True),
        ("device_id", "not-a-device"),
        ("parents", "not-a-list"),
        ("operation", "merge"),
        ("changes", None),
    ],
)
def test_sync_fixture_uses_production_event_validation(field, invalid_value):
    module = checks()
    fixture = json.loads(
        (FIXTURE_ROOT / "sync-event.json").read_text(encoding="utf-8")
    )
    fixture[field] = invalid_value
    with pytest.raises(ValueError):
        module["validate_fixture"]("sync-event", fixture)
