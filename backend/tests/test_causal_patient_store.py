import copy
import os
import uuid

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from lifeledger.causal_device_approval import ensure_schema as ensure_approval_schema, is_approved
from lifeledger.causal_patient_event import sign_event
from lifeledger.causal_patient_store import create_local, ensure_schema, receive, retry_pending
from lifeledger.database import connect, initialize, transaction


def new_id():
    return str(uuid.uuid4())


@pytest.fixture
def stores(tmp_path):
    key = os.urandom(32)
    paths = [tmp_path / "a.sqlite3", tmp_path / "b.sqlite3"]
    for path in paths:
        db = initialize(path, key)
        db.close()
        with transaction(path, key) as db:
            ensure_schema(db)
            db.execute("CREATE TABLE projected(event_id TEXT PRIMARY KEY)")
    return paths, key


def project(connection, event):
    connection.execute("INSERT INTO projected VALUES (?)", (event["event_id"],))


def always_authorize(event):
    return True


def create_baseline(db, key, device, epoch, resource_id):
    return create_local(
        db, key, device, epoch, resource_id, [], "create",
        {
            "current_name": "Synthetic", "previous_names": [], "birth_date": "2000-01-01",
            "gender": "unknown", "telecom": [], "addresses": [],
        },
        authorize=always_authorize, project=project,
    )


def test_two_stores_gap_duplicate_restart_and_no_remote_republication(stores):
    (a, b), key = stores
    device, epoch, resource_id = Ed25519PrivateKey.generate(), new_id(), new_id()
    with transaction(a, key) as db:
        baseline = create_baseline(db, key, device, epoch, resource_id)
        update = create_local(
            db, key, device, epoch, resource_id, [baseline["event"]["event_id"]], "update",
            {"current_name": "Changed"}, authorize=always_authorize, project=project,
        )
        assert [baseline["event"]["device_sequence"], update["event"]["device_sequence"]] == [1, 2]
        assert db.execute("SELECT COUNT(*) FROM causal_patient_outbox").fetchone()[0] == 2
    with transaction(b, key) as db:
        assert receive(db, key, update, authorize=always_authorize, project=project) == "pending"
        assert receive(db, key, update, authorize=always_authorize, project=project) == "duplicate"
        assert db.execute("SELECT COUNT(*) FROM projected").fetchone()[0] == 0
    with transaction(b, key) as db:
        assert receive(db, key, baseline, authorize=always_authorize, project=project) == "accepted"
        assert db.execute("SELECT COUNT(*) FROM projected").fetchone()[0] == 2
        assert db.execute("SELECT COUNT(*) FROM causal_patient_outbox").fetchone()[0] == 0
    with transaction(b, key) as db:
        assert receive(db, key, update, authorize=always_authorize, project=project) == "duplicate"
        retry_pending(db, key, authorize=always_authorize, project=project)
        assert db.execute("SELECT COUNT(*) FROM projected").fetchone()[0] == 2
        assert db.execute("SELECT COUNT(*) FROM causal_patient_outbox").fetchone()[0] == 0


def test_changed_event_id_and_sequence_reuse_are_quarantined(stores):
    (a, b), key = stores
    device = Ed25519PrivateKey.generate()
    with transaction(a, key) as db:
        original = create_baseline(db, key, device, new_id(), new_id())
    changed = copy.deepcopy(original["event"])
    changed["changes"]["current_name"] = "Different"
    altered = sign_event(changed, device)
    changed["event_id"] = new_id()
    sequence_reuse = sign_event(changed, device)
    with transaction(b, key) as db:
        assert receive(db, key, original, authorize=always_authorize, project=project) == "accepted"
        assert receive(db, key, altered, authorize=always_authorize, project=project) == "quarantined"
        assert receive(db, key, sequence_reuse, authorize=always_authorize, project=project) == "quarantined"
        assert db.execute("SELECT COUNT(*) FROM projected").fetchone()[0] == 1
        assert {row[0] for row in db.execute("SELECT reason FROM causal_patient_quarantine")} == {
            "event_id_reuse", "sequence_reuse"
        }


def test_sequence_collision_halts_only_affected_epoch_and_quarantines_pending(stores):
    (a, b), key = stores
    device, epoch, resource = Ed25519PrivateKey.generate(), new_id(), new_id()
    with transaction(a, key) as db:
        base = create_baseline(db, key, device, epoch, resource)
        child = create_local(
            db, key, device, epoch, resource, [base["event"]["event_id"]], "update",
            {"gender": "female"}, authorize=always_authorize, project=project,
        )
    collision = copy.deepcopy(child["event"])
    collision["event_id"] = new_id()
    collision["changes"] = {"gender": "male"}
    with transaction(b, key) as db:
        assert receive(db, key, child, authorize=always_authorize, project=project) == "pending"
        assert receive(db, key, sign_event(collision, device), authorize=always_authorize,
                       project=project) == "quarantined"
        assert db.execute("SELECT state FROM causal_patient_events WHERE event_id = ?",
                          (child["event"]["event_id"],)).fetchone()[0] == "quarantined"
    with transaction(b, key) as db:
        assert receive(db, key, base, authorize=always_authorize, project=project) == "quarantined"
        assert db.execute("SELECT COUNT(*) FROM projected").fetchone()[0] == 0
        unrelated = create_baseline(db, key, device, new_id(), new_id())
        assert unrelated["event"]["device_sequence"] == 1
        assert db.execute("SELECT COUNT(*) FROM projected").fetchone()[0] == 1
        assert db.execute("SELECT reason FROM causal_patient_halted_streams").fetchone()[0] == "sequence_reuse"


def test_event_id_collision_halts_signing_epoch(stores):
    (a, b), key = stores
    device, epoch = Ed25519PrivateKey.generate(), new_id()
    with transaction(a, key) as db:
        original = create_baseline(db, key, device, epoch, new_id())
        later = create_baseline(db, key, device, epoch, new_id())
    altered = copy.deepcopy(original["event"])
    altered["changes"]["current_name"] = "Altered"
    with transaction(b, key) as db:
        assert receive(db, key, original, authorize=always_authorize, project=project) == "accepted"
        assert receive(db, key, sign_event(altered, device), authorize=always_authorize,
                       project=project) == "quarantined"
    with transaction(b, key) as db:
        assert receive(db, key, later, authorize=always_authorize, project=project) == "quarantined"
        assert db.execute("SELECT COUNT(*) FROM projected").fetchone()[0] == 1
        assert db.execute("SELECT reason FROM causal_patient_halted_streams").fetchone()[0] == "event_id_reuse"


def test_failed_projection_rolls_back_event_sequence_and_outbox(stores):
    (a, _), key = stores
    device, epoch, resource = Ed25519PrivateKey.generate(), new_id(), new_id()

    def fail_projection(db, event):
        project(db, event)
        raise RuntimeError("simulated failure")

    with transaction(a, key) as db:
        with pytest.raises(RuntimeError, match="simulated failure"):
            create_local(
                db, key, device, epoch, resource, [], "create",
                {"current_name": "Synthetic", "previous_names": [], "birth_date": "2000-01-01",
                 "gender": "unknown", "telecom": [], "addresses": []},
                authorize=always_authorize, project=fail_projection,
            )
        for table in ("causal_patient_events", "causal_patient_outbox", "projected"):
            assert db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0
        event = create_baseline(db, key, device, epoch, resource)
        assert event["event"]["device_sequence"] == 1


def test_store_accepts_more_than_1024_events_in_one_stream(stores):
    (a, _), key = stores
    device, epoch, resource = Ed25519PrivateKey.generate(), new_id(), new_id()
    with transaction(a, key) as db:
        event = create_baseline(db, key, device, epoch, resource)
        for index in range(1024):
            event = create_local(
                db, key, device, epoch, resource, [event["event"]["event_id"]], "update",
                {"current_name": str(index)}, authorize=always_authorize, project=project,
            )
        assert event["event"]["device_sequence"] == 1025
        assert db.execute("SELECT COUNT(*) FROM causal_patient_events").fetchone()[0] == 1025


def test_pending_policy_is_rechecked_before_projection(stores):
    (a, b), key = stores
    device, epoch, resource = Ed25519PrivateKey.generate(), new_id(), new_id()
    with transaction(a, key) as db:
        base = create_baseline(db, key, device, epoch, resource)
        child = create_local(
            db, key, device, epoch, resource, [base["event"]["event_id"]], "update",
            {"gender": "female"}, authorize=always_authorize, project=project,
        )
    with transaction(b, key) as db:
        assert receive(db, key, child, authorize=always_authorize, project=project) == "pending"
        policy = lambda event: event["event_id"] != child["event"]["event_id"]
        assert receive(db, key, base, authorize=policy, project=project) == "accepted"
        assert db.execute("SELECT COUNT(*) FROM projected").fetchone()[0] == 1
        retry_pending(db, key, authorize=always_authorize, project=project)
        assert db.execute("SELECT COUNT(*) FROM projected").fetchone()[0] == 2


def test_tampered_pending_parent_index_cannot_make_event_ready(stores):
    (a, b), key = stores
    device, epoch, resource = Ed25519PrivateKey.generate(), new_id(), new_id()
    with transaction(a, key) as db:
        base = create_baseline(db, key, device, epoch, resource)
        child = create_local(
            db, key, device, epoch, resource, [base["event"]["event_id"]], "update",
            {"gender": "female"}, authorize=always_authorize, project=project,
        )
    with transaction(b, key) as db:
        assert receive(db, key, child, authorize=always_authorize, project=project) == "pending"
        db.execute("DELETE FROM causal_patient_parents WHERE event_id = ?", (child["event"]["event_id"],))
        retry_pending(db, key, authorize=always_authorize, project=project)
        assert db.execute("SELECT state FROM causal_patient_events").fetchone()[0] == "quarantined"
        assert db.execute("SELECT COUNT(*) FROM projected").fetchone()[0] == 0


def test_cycle_and_cross_resource_parents_cannot_be_applied(stores):
    (a, b), key = stores
    device, epoch, resource = Ed25519PrivateKey.generate(), new_id(), new_id()
    with transaction(a, key) as db:
        base = create_baseline(db, key, device, epoch, resource)
    template = copy.deepcopy(base["event"])
    first, second = new_id(), new_id()
    template.update(event_id=first, device_sequence=2, operation="update", changes={"gender": "other"},
                    parents=[second])
    one = sign_event(template, device)
    template.update(event_id=second, device_sequence=3, parents=[first])
    two = sign_event(template, device)
    foreign = copy.deepcopy(base["event"])
    foreign.update(event_id=new_id(), device_sequence=4, resource_id=new_id(),
                   operation="update", parents=[base["event"]["event_id"]], changes={"gender": "male"})
    with transaction(b, key) as db:
        assert receive(db, key, one, authorize=always_authorize, project=project) == "pending"
        assert receive(db, key, two, authorize=always_authorize, project=project) == "quarantined"
        assert receive(db, key, base, authorize=always_authorize, project=project) == "accepted"
        assert receive(db, key, sign_event(foreign, device), authorize=always_authorize,
                       project=project) == "quarantined"
        assert db.execute("SELECT COUNT(*) FROM projected").fetchone()[0] == 1


def test_sequence_must_follow_same_device_ancestor_even_across_devices(stores):
    (a, b), key = stores
    device, other, epoch, resource = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate(), new_id(), new_id()
    with transaction(a, key) as db:
        base = create_baseline(db, key, device, epoch, resource)
        higher = create_local(
            db, key, device, epoch, resource, [base["event"]["event_id"]], "update",
            {"gender": "female"}, authorize=always_authorize, project=project,
        )
        middle = create_local(
            db, key, other, new_id(), resource, [higher["event"]["event_id"]], "update",
            {"gender": "other"}, authorize=always_authorize, project=project,
        )
    backward = copy.deepcopy(higher["event"])
    backward.update(
        event_id=new_id(), device_sequence=1,
        parents=[middle["event"]["event_id"]], changes={"gender": "male"},
    )
    # Use an unseen device epoch for the ancestor and descendant, then give
    # the ancestor a higher sequence so this does not rely on a collision.
    backward_epoch = new_id()
    higher_event = copy.deepcopy(higher["event"])
    higher_event.update(device_epoch=backward_epoch, device_sequence=3)
    higher = sign_event(higher_event, device)
    middle_event = copy.deepcopy(middle["event"])
    middle = sign_event(middle_event, other)
    backward["device_epoch"] = backward_epoch
    backward = sign_event(backward, device)
    with transaction(b, key) as db:
        assert receive(db, key, backward, authorize=always_authorize, project=project) == "pending"
        assert receive(db, key, middle, authorize=always_authorize, project=project) == "pending"
        assert receive(db, key, higher, authorize=always_authorize, project=project) == "pending"
        assert receive(db, key, base, authorize=always_authorize, project=project) == "accepted"
        assert db.execute("SELECT state FROM causal_patient_events WHERE event_id = ?",
                          (backward["event"]["event_id"],)).fetchone()[0] == "quarantined"
        assert db.execute("SELECT reason FROM causal_patient_quarantine WHERE event_id = ?",
                          (backward["event"]["event_id"],)).fetchone()[0] == "sequence_not_after_ancestor"
        assert db.execute("SELECT COUNT(*) FROM projected").fetchone()[0] == 3


def test_independent_events_accept_reordered_device_sequences(stores):
    (a, b), key = stores
    device, epoch = Ed25519PrivateKey.generate(), new_id()
    with transaction(a, key) as db:
        first = create_baseline(db, key, device, epoch, new_id())
        second = create_baseline(db, key, device, epoch, new_id())
    with transaction(b, key) as db:
        assert receive(db, key, second, authorize=always_authorize, project=project) == "accepted"
        assert receive(db, key, first, authorize=always_authorize, project=project) == "accepted"
        assert db.execute("SELECT COUNT(*) FROM projected").fetchone()[0] == 2


def test_rejects_unauthorized_event_and_requires_transaction(stores):
    (a, b), key = stores
    with transaction(a, key) as db:
        event = create_baseline(db, key, Ed25519PrivateKey.generate(), new_id(), new_id())
    with transaction(b, key) as db:
        with pytest.raises(PermissionError):
            receive(db, key, event, authorize=lambda _: False, project=project)
        assert db.execute("SELECT COUNT(*) FROM causal_patient_events").fetchone()[0] == 0
    db = connect(b, key)
    try:
        with pytest.raises(RuntimeError, match="active write transaction"):
            receive(db, key, event, authorize=always_authorize, project=project)
    finally:
        db.close()


def test_approval_is_rechecked_before_a_pending_event_is_projected(stores):
    (source, recipient), key = stores
    parent_device, child_device = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    parent_epoch, child_epoch, resource = new_id(), new_id(), new_id()
    with transaction(source, key) as db:
        parent = create_baseline(db, key, parent_device, parent_epoch, resource)
        child = create_local(
            db, key, child_device, child_epoch, resource, [parent["event"]["event_id"]], "update",
            {"gender": "female"}, authorize=always_authorize, project=project,
        )
    with transaction(recipient, key) as db:
        ensure_approval_schema(db)
        for event in (parent["event"], child["event"]):
            db.execute(
                "INSERT INTO causal_device_approvals"
                "(owner_id, device_id, device_epoch, label, approved_at) VALUES (?, ?, ?, ?, ?)",
                ("owner", event["device_id"], event["device_epoch"], "test", "now"),
            )
        policy = lambda event: is_approved(db, "owner", event)
        assert receive(db, key, child, authorize=policy, project=project) == "pending"
        db.execute(
            "UPDATE causal_device_approvals SET revoked_at = ? WHERE device_id = ? AND device_epoch = ?",
            ("now", child["event"]["device_id"], child_epoch),
        )
        assert receive(db, key, parent, authorize=policy, project=project) == "accepted"
        assert [row[0] for row in db.execute("SELECT event_id FROM projected")] == [
            parent["event"]["event_id"]
        ]
        assert db.execute("SELECT state FROM causal_patient_events WHERE event_id = ?",
                          (child["event"]["event_id"],)).fetchone()[0] == "pending"
