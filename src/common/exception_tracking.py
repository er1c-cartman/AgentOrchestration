"""Sanitized exception event tracking."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Dict, Iterable, Optional


LOOKUP_FIELDS = (
    "task_id",
    "execution_id",
    "agent_id",
    "workflow_id",
    "run_id",
    "step_id",
)

RAW_CONTEXT_FIELDS = {
    "args",
    "authorization",
    "body",
    "config",
    "cookie",
    "headers",
    "kwargs",
    "local",
    "locals",
    "local_variables",
    "password",
    "payload",
    "raw",
    "raw_payload",
    "request",
    "response",
    "secret",
    "token",
    "variables",
}


def _is_scalar(value: Any) -> bool:
    return isinstance(value, (str, int, float)) and not isinstance(value, bool)


def _safe_scalar(value: Any) -> Optional[Any]:
    if not _is_scalar(value):
        return None
    if isinstance(value, str):
        value = value.strip()
        if not value:
            return None
        return value[:128]
    return value


def _normalized_key(key: Any) -> str:
    return str(key).strip().lower().replace("-", "_")


def _find_task_id(value: Any, *, depth: int = 0) -> Optional[Any]:
    if depth > 6:
        return None
    if not isinstance(value, Mapping):
        return None

    for key in ("task_id", "id"):
        if key in value:
            found = _safe_scalar(value[key])
            if found is not None:
                return found

    task = value.get("task")
    if isinstance(task, Mapping):
        found = _find_task_id(task, depth=depth + 1)
        if found is not None:
            return found

    for nested in value.values():
        if isinstance(nested, Mapping):
            found = _find_task_id(nested, depth=depth + 1)
            if found is not None:
                return found
    return None


def _count_dropped_fields(value: Any, *, depth: int = 0) -> int:
    if depth > 6 or not isinstance(value, Mapping):
        return 0

    dropped = 0
    for key, nested in value.items():
        normalized = _normalized_key(key)
        if normalized in RAW_CONTEXT_FIELDS:
            dropped += 1
            continue
        if isinstance(nested, Mapping):
            dropped += _count_dropped_fields(nested, depth=depth + 1)
    return dropped


def _copy_lookup_fields(
    event: Dict[str, Any],
    sources: Iterable[Mapping[str, Any]],
) -> None:
    for source in sources:
        for field in LOOKUP_FIELDS:
            if field in event or field not in source:
                continue
            value = _safe_scalar(source[field])
            if value is not None:
                event[field] = value


def sanitize_exception_context(
    context: Optional[Mapping[str, Any]] = None,
    *,
    error: Optional[BaseException] = None,
    task_id: Any = None,
    execution_id: Any = None,
    agent_id: Any = None,
    workflow_id: Any = None,
    run_id: Any = None,
    step_id: Any = None,
) -> Dict[str, Any]:
    """Return an allow-listed exception event without raw runtime context."""
    event: Dict[str, Any] = {
        "error_class": error.__class__.__name__ if error else "Exception",
        "sanitized": True,
    }
    explicit_fields = {
        "task_id": task_id,
        "execution_id": execution_id,
        "agent_id": agent_id,
        "workflow_id": workflow_id,
        "run_id": run_id,
        "step_id": step_id,
    }
    _copy_lookup_fields(event, (explicit_fields,))

    if context is not None:
        _copy_lookup_fields(event, (context,))
        if "task_id" not in event:
            found_task_id = _find_task_id(context)
            if found_task_id is not None:
                event["task_id"] = found_task_id
        dropped = _count_dropped_fields(context)
        if dropped:
            event["dropped_field_count"] = dropped

    return event


class ExceptionTracker:
    """In-memory exception event collector for tests and dashboards."""

    def __init__(self) -> None:
        self._events = []

    def capture_exception(
        self,
        error: BaseException,
        context: Optional[Mapping[str, Any]] = None,
        **lookup_fields: Any,
    ) -> Dict[str, Any]:
        event = sanitize_exception_context(
            context,
            error=error,
            **lookup_fields,
        )
        self._events.append(dict(event))
        return event

    def events(self):
        return [dict(event) for event in self._events]
