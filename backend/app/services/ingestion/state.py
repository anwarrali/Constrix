from __future__ import annotations

UPLOADED = "UPLOADED"
VALIDATING = "VALIDATING"
CLASSIFIED = "CLASSIFIED"
QUEUED = "QUEUED"
PROCESSING = "PROCESSING"
READY = "READY"
PARTIAL = "PARTIAL"
FAILED = "FAILED"

OUTCOME_STATUSES = frozenset({READY, PARTIAL, FAILED})

SETTLED_STATUSES = frozenset({READY, PARTIAL, FAILED})

TRANSITIONS: dict[str, frozenset[str]] = {
    UPLOADED: frozenset({VALIDATING, FAILED}),
    VALIDATING: frozenset({CLASSIFIED, FAILED}),
    CLASSIFIED: frozenset({QUEUED, FAILED}),
    QUEUED: frozenset({PROCESSING, READY, PARTIAL, FAILED}),
    PROCESSING: frozenset({READY, PARTIAL, FAILED}),
    READY: frozenset({QUEUED}),
    PARTIAL: frozenset({QUEUED}),
    FAILED: frozenset({QUEUED}),
}

PROGRESS: dict[str, int] = {
    UPLOADED: 5, VALIDATING: 15, CLASSIFIED: 30, QUEUED: 40,
    PROCESSING: 60, READY: 100, PARTIAL: 100, FAILED: 100,
}


class InvalidTransition(ValueError):
    pass


def can_transition(current: str, target: str) -> bool:
    return target in TRANSITIONS.get(current, frozenset())


def assert_transition(current: str, target: str) -> None:
    if current == target:
        return
    if not can_transition(current, target):
        raise InvalidTransition(f"Invalid ingestion transition {current} -> {target}")
