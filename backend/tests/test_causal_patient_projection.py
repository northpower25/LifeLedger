import os
import uuid

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from lifeledger.causal_patient_projection import (
    apply_patient_event,
    ensure_projection_schema,
    read_patient_projection,
    rebuild_patient_projection,
)
from lifeledger.causal_patient_store import create_local, ensure_schema, receive
from lifeledger.database import initialize, transaction


def new_id():
    return str(uuid.uuid4())


@pytest.fixture
def devices(tmp_path):
    result = []
    for name in ("a", "b"):
        path, key = tmp_path / f"{name}.sqlite3", os.urandom(32)
        initialize(path, key).close()
        with transaction(path, key) as db:
            ensure_schema(db)
            ensure_projection_schema(db)
        result.append((path, key, Ed25519PrivateKey.generate(), new_id()))
    return result


def projector(key):
    def apply(db, event):
        apply_patient_event(db, key, event)
    return apply


def auth(event):
    return True


def local(db, device, resource, parents, op, changes):
    _, key, private_key, epoch = device
    return create_local(
        db, key, private_key, epoch, resource, sorted(parents), op, changes,
        authorize=auth, project=projector(key),
    )


def incoming(db, device, event):
    return receive(db, device[1], event, authorize=auth, project=projector(device[1]))


def baseline(db, device, resource):
    return local(db, device, resource, [], "create", {
        "current_name": "Synthetic", "previous_names": [], "birth_date": "2000-01-01",
        "gender": "unknown", "telecom": [], "addresses": [],
    })


def test_convergence_manual_resolution_and_rebuild(devices):
    a, b = devices
    resource = new_id()
    with transaction(a[0], a[1]) as db:
        base = baseline(db, a, resource)
    with transaction(b[0], b[1]) as db:
        assert incoming(db, b, base) == "accepted"
        gender = local(db, b, resource, [base["event"]["event_id"]], "update", {"gender": "female"})
    with transaction(a[0], a[1]) as db:
        name = local(db, a, resource, [base["event"]["event_id"]], "update", {"current_name": "New"})
        assert incoming(db, a, gender) == "accepted"
    with transaction(b[0], b[1]) as db:
        assert incoming(db, b, name) == "accepted"
    heads = [name["event"]["event_id"], gender["event"]["event_id"]]
    with transaction(a[0], a[1]) as db:
        left = local(db, a, resource, heads, "update", {"addresses": [{"city": "A"}]})
    with transaction(b[0], b[1]) as db:
        right = local(db, b, resource, heads, "update", {"addresses": [{"city": "B"}]})
        assert incoming(db, b, left) == "accepted"
        before = read_patient_projection(db, b[1], resource)
        assert before["values"]["current_name"] == "New"
        assert before["values"]["gender"] == "female"
        assert len(before["conflicts"]["addresses"]) == 2
        outbox = db.execute("SELECT COUNT(*) FROM causal_patient_outbox").fetchone()[0]
        rebuild_patient_projection(db, b[1], resource, authorize_historical=auth)
        assert read_patient_projection(db, b[1], resource) == before
        assert db.execute("SELECT COUNT(*) FROM causal_patient_outbox").fetchone()[0] == outbox
    with transaction(a[0], a[1]) as db:
        assert incoming(db, a, right) == "accepted"
        assert read_patient_projection(db, a[1], resource) == before
        resolution = local(
            db, a, resource, [left["event"]["event_id"], right["event"]["event_id"]],
            "update", {"addresses": [{"city": "B"}]},
        )
        after = read_patient_projection(db, a[1], resource)
        assert after["values"]["addresses"] == [{"city": "B"}]
        assert not after["conflicts"]
        rows = db.execute("SELECT payload FROM causal_patient_field_variants").fetchall()
        assert all(b"Synthetic" not in row[0] for row in rows)
    with transaction(b[0], b[1]) as db:
        assert incoming(db, b, resolution) == "accepted"
        assert read_patient_projection(db, b[1], resource) == after


def test_parallel_identical_values_converge_without_conflict(devices):
    a, b = devices
    resource = new_id()
    with transaction(a[0], a[1]) as db:
        base = baseline(db, a, resource)
    with transaction(b[0], b[1]) as db:
        incoming(db, b, base)
        left = local(db, b, resource, [base["event"]["event_id"]], "update", {"gender": "female"})
    with transaction(a[0], a[1]) as db:
        right = local(db, a, resource, [base["event"]["event_id"]], "update", {"gender": "female"})
        incoming(db, a, left)
    with transaction(b[0], b[1]) as db:
        incoming(db, b, right)
        projection = read_patient_projection(db, b[1], resource)
        assert projection["values"]["gender"] == "female"
        assert projection["conflicts"] == {}


def test_concurrent_tombstone_hides_resource_on_both_devices_and_rebuild(devices):
    a, b = devices
    resource = new_id()
    with transaction(a[0], a[1]) as db:
        base = baseline(db, a, resource)
    with transaction(b[0], b[1]) as db:
        incoming(db, b, base)
        update = local(db, b, resource, [base["event"]["event_id"]], "update", {"current_name": "New"})
    with transaction(a[0], a[1]) as db:
        deletion = local(db, a, resource, [base["event"]["event_id"]], "tombstone", {})
        incoming(db, a, update)
        assert read_patient_projection(db, a[1], resource)["deleted"] is True
    with transaction(b[0], b[1]) as db:
        incoming(db, b, deletion)
        assert read_patient_projection(db, b[1], resource)["values"] == {}
        rebuild_patient_projection(db, b[1], resource, authorize_historical=auth)
        assert read_patient_projection(db, b[1], resource)["deleted"] is True


def test_gap_is_visible_and_rebuild_rejects_tampered_parent_index(devices):
    a, b = devices
    resource = new_id()
    with transaction(a[0], a[1]) as db:
        base = baseline(db, a, resource)
        child = local(db, a, resource, [base["event"]["event_id"]], "update", {"current_name": "New"})
    with transaction(b[0], b[1]) as db:
        assert incoming(db, b, child) == "pending"
        pending = read_patient_projection(db, b[1], resource)
        assert pending["pending"] == 1
        assert pending["missing_parents"] == [base["event"]["event_id"]]
        assert incoming(db, b, base) == "accepted"
        before = read_patient_projection(db, b[1], resource)
        assert before["pending"] == 0
        with pytest.raises(PermissionError, match="historical event"):
            rebuild_patient_projection(db, b[1], resource, authorize_historical=lambda _: False)
        assert read_patient_projection(db, b[1], resource) == before
        db.execute("DELETE FROM causal_patient_parents WHERE event_id = ?", (child["event"]["event_id"],))
        with pytest.raises(ValueError, match="parents do not match"):
            rebuild_patient_projection(db, b[1], resource, authorize_historical=auth)
        assert read_patient_projection(db, b[1], resource) == before
