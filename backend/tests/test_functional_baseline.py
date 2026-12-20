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
    assert module["check_openapi_pair"](openapi) == []
    assert module["check_frontend_paths"](openapi) == []

    invalid_contract = copy.deepcopy(openapi)
    del invalid_contract["paths"]["/api/v1/coverages"]["post"]
    method_errors = module["check_frontend_paths"](invalid_contract)
    assert any(
        "POST /api/v1/coverages is missing from the OpenAPI contract" in error
        for error in method_errors
    )
    assert module["unresolved_frontend_calls"]()


@pytest.mark.contract
def test_requirement_matrix_is_complete_and_paths_exist():
    assert checks()["check_fixtures"]() == []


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
