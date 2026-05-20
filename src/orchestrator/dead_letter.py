"""Dead-letter queue redaction and audited raw access helpers."""

from __future__ import annotations

import copy
import time
from typing import Any, Dict, List, Optional
from uuid import uuid4


SENSITIVE_KEYWORDS = (
    "accesskey",
    "accesstoken",
    "apikey",
    "authorization",
    "bearer",
    "cookie",
    "credential",
    "password",
    "privatekey",
    "refreshtoken",
    "secret",
    "session",
    "ssn",
    "token",
)


def _normalized_key(key: Any) -> str:
    return "".join(ch for ch in str(key).lower() if ch.isalnum())


def _is_sensitive_key(key: Any) -> bool:
    normalized = _normalized_key(key)
    return any(keyword in normalized for keyword in SENSITIVE_KEYWORDS)


def _scalar_summary(value: Any) -> Dict[str, Any]:
    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"type": "boolean"}
    if isinstance(value, (int, float)):
        return {"type": "number"}
    if isinstance(value, str):
        return {"type": "string", "length": len(value)}
    return {"type": type(value).__name__}


def redact_for_summary(value: Any, *, key: Optional[Any] = None) -> Any:
    """Return a shape-preserving summary without exposing scalar values."""

    if key is not None and _is_sensitive_key(key):
        return "<redacted>"
    if isinstance(value, dict):
        return {
            str(item_key): redact_for_summary(item_value, key=item_key)
            for item_key, item_value in value.items()
        }
    if isinstance(value, list):
        return {
            "type": "array",
            "length": len(value),
            "items": [redact_for_summary(item) for item in value[:5]],
            "truncated": max(len(value) - 5, 0),
        }
    return _scalar_summary(value)


def payload_summary(payload: Any) -> Dict[str, Any]:
    if isinstance(payload, dict):
        return {
            "type": "object",
            "keys": sorted(str(key) for key in payload.keys()),
            "redacted": redact_for_summary(payload),
        }
    if isinstance(payload, list):
        return redact_for_summary(payload)
    return _scalar_summary(payload)


class DeadLetterQueueViewer:
    """Stores failed tasks and exposes redacted views by default."""

    def __init__(self):
        self._entries: Dict[str, Dict[str, Any]] = {}
        self._audit_log: List[Dict[str, Any]] = []

    def record(
        self,
        task: Dict[str, Any],
        *,
        queue: str = "default",
        reason: str = "task failed",
    ) -> str:
        entry_id = str(uuid4())
        task_copy = copy.deepcopy(task)
        entry = {
            "id": entry_id,
            "task_id": task_copy.get("id"),
            "queue": queue,
            "failed_at": time.time(),
            "reason": reason,
            "task": task_copy,
        }
        self._entries[entry_id] = entry
        return entry_id

    def list_entries(self) -> List[Dict[str, Any]]:
        return [
            self._to_redacted_entry(entry)
            for entry in self._entries.values()
        ]

    def get_entry(self, entry_id: str) -> Dict[str, Any]:
        if entry_id not in self._entries:
            raise KeyError(entry_id)
        return self._to_redacted_entry(self._entries[entry_id])

    def get_raw_entry(
        self,
        entry_id: str,
        *,
        actor: str,
        reason: str,
    ) -> Dict[str, Any]:
        if not actor or not actor.strip():
            raise ValueError("actor is required for raw dead-letter access")
        if not reason or not reason.strip():
            raise ValueError("reason is required for raw dead-letter access")
        if entry_id not in self._entries:
            raise KeyError(entry_id)

        audit_entry = {
            "entry_id": entry_id,
            "actor": actor.strip(),
            "reason": reason.strip(),
            "accessed_at": time.time(),
        }
        self._audit_log.append(audit_entry)
        return copy.deepcopy(self._entries[entry_id])

    def audit_log(self) -> List[Dict[str, Any]]:
        return copy.deepcopy(self._audit_log)

    def _to_redacted_entry(self, entry: Dict[str, Any]) -> Dict[str, Any]:
        task = entry["task"]
        payload = task.get("payload", {})
        return {
            "id": entry["id"],
            "task_id": entry["task_id"],
            "queue": entry["queue"],
            "failed_at": entry["failed_at"],
            "task_type": task.get("type"),
            "retries": task.get("retries", 0),
            "failure_reason": _scalar_summary(entry.get("reason")),
            "payload_summary": payload_summary(payload),
            "raw_payload_available": True,
        }
