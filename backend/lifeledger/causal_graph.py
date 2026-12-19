"""Side-effect-free parent graph checks, not an event acceptance mechanism."""

from collections import defaultdict, deque
from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class ParentGraph:
    ready: frozenset[str]
    pending: frozenset[str]
    missing: frozenset[str]


def inspect_parents(parents: Mapping[str, tuple[str, ...]]) -> ParentGraph:
    """Classify a finite graph without treating absent ancestors as conflicts.

    Callers must bound the graph and independently validate event content,
    resource ownership, integrity, authorization and persistence.
    """
    children: dict[str, list[str]] = defaultdict(list)
    remaining: dict[str, int] = {}
    missing: set[str] = set()
    blocked: set[str] = set()

    for event_id, predecessors in parents.items():
        if not isinstance(event_id, str) or not event_id:
            raise ValueError("invalid event id")
        if any(not isinstance(parent, str) or not parent for parent in predecessors):
            raise ValueError("invalid parent id")
        if len(set(predecessors)) != len(predecessors):
            raise ValueError("duplicate parent")
        if event_id in predecessors:
            raise ValueError("self parent")
        remaining[event_id] = 0
        for parent in predecessors:
            if parent in parents:
                children[parent].append(event_id)
                remaining[event_id] += 1
            else:
                missing.add(parent)
                blocked.add(event_id)

    queue = deque(event_id for event_id, count in remaining.items() if count == 0)
    ready: set[str] = set()
    visited = 0
    while queue:
        event_id = queue.popleft()
        visited += 1
        if event_id not in blocked:
            ready.add(event_id)
        for child in children[event_id]:
            if event_id in blocked:
                blocked.add(child)
            remaining[child] -= 1
            if remaining[child] == 0:
                queue.append(child)

    if visited != len(parents):
        raise ValueError("cyclic parent graph")
    return ParentGraph(frozenset(ready), frozenset(blocked), frozenset(missing))
