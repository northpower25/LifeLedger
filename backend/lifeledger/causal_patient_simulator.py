"""Synthetic in-memory causal projection; not an event store or sync protocol."""

from collections import defaultdict
from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass
from heapq import heappop, heappush
import json
from typing import Any

from .causal_graph import inspect_parents

MAX_EVENTS = 1024
MAX_PARENTS = 32
MAX_CHANGE_BYTES = 60_000
PATIENT_FIELDS = frozenset(
    {"current_name", "previous_names", "birth_date", "gender", "telecom", "addresses"}
)


@dataclass(frozen=True)
class PatientChange:
    resource_id: str
    parents: tuple[str, ...]
    changes: Mapping[str, Any]


@dataclass(frozen=True)
class FieldVariant:
    event_id: str
    value: Any


@dataclass(frozen=True)
class PatientProjection:
    values: dict[str, Any]
    conflicts: dict[str, tuple[FieldVariant, ...]]
    heads: frozenset[str]
    pending: frozenset[str]
    missing: frozenset[str]


def project_patient(
    resource_id: str, events: Mapping[str, PatientChange]
) -> PatientProjection:
    """Project validated synthetic field changes without creating events.

    The caller must validate patient values and event authorization, integrity,
    ID uniqueness, resource relationships, and storage before use. Tombstones,
    restore, and historical policy are intentionally not implemented.
    """
    if not isinstance(resource_id, str) or not resource_id:
        raise ValueError("invalid resource id")
    if len(events) > MAX_EVENTS:
        raise ValueError("too many events")
    parents: dict[str, tuple[str, ...]] = {}
    for event_id, event in events.items():
        if not isinstance(event, PatientChange) or event.resource_id != resource_id:
            raise ValueError("invalid event resource")
        if not isinstance(event.parents, tuple) or len(event.parents) > MAX_PARENTS:
            raise ValueError("invalid parents")
        if not isinstance(event.changes, dict) or not event.changes:
            raise ValueError("invalid changes")
        if not set(event.changes) <= PATIENT_FIELDS:
            raise ValueError("unsupported patient field")
        try:
            encoded = json.dumps(
                event.changes, ensure_ascii=True, sort_keys=True, allow_nan=False
            ).encode("ascii")
        except (ValueError, TypeError, RecursionError) as exc:
            raise ValueError("invalid changes") from exc
        if len(encoded) > MAX_CHANGE_BYTES:
            raise ValueError("changes too large")
        parents[event_id] = event.parents

    graph = inspect_parents(parents)
    children: dict[str, list[str]] = defaultdict(list)
    remaining: dict[str, int] = {}
    for event_id in graph.ready:
        remaining[event_id] = len(parents[event_id])
        for parent in parents[event_id]:
            children[parent].append(event_id)

    ordered_ids = sorted(graph.ready)
    indexes = {event_id: index for index, event_id in enumerate(ordered_ids)}
    queue: list[str] = []
    for event_id, count in remaining.items():
        if not count:
            heappush(queue, event_id)
    ancestry: dict[str, int] = {}
    candidates: dict[str, list[str]] = defaultdict(list)
    while queue:
        event_id = heappop(queue)
        ancestors = 0
        for parent in parents[event_id]:
            ancestors |= ancestry[parent] | (1 << indexes[parent])
        ancestry[event_id] = ancestors
        for field in events[event_id].changes:
            candidates[field] = [
                candidate for candidate in candidates[field]
                if not (ancestors & (1 << indexes[candidate]))
            ]
            candidates[field].append(event_id)
        for child in children[event_id]:
            remaining[child] -= 1
            if not remaining[child]:
                heappush(queue, child)

    values: dict[str, Any] = {}
    conflicts: dict[str, tuple[FieldVariant, ...]] = {}
    for field, event_ids in candidates.items():
        if len(event_ids) == 1:
            values[field] = deepcopy(events[event_ids[0]].changes[field])
        else:
            conflicts[field] = tuple(
                FieldVariant(event_id, deepcopy(events[event_id].changes[field]))
                for event_id in sorted(event_ids)
            )
    return PatientProjection(
        values=values,
        conflicts=conflicts,
        heads=frozenset(event_id for event_id in graph.ready if not children[event_id]),
        pending=graph.pending,
        missing=graph.missing,
    )
