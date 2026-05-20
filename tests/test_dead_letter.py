import asyncio
import json

import pytest

from src.orchestrator.dead_letter import DeadLetterQueueViewer
from src.orchestrator.scheduler import TaskScheduler


def test_dead_letter_view_defaults_to_redacted_payload_summary():
    viewer = DeadLetterQueueViewer()
    viewer.record(
        {
            "id": "task-1",
            "type": "payment.retry",
            "retries": 3,
            "payload": {
                "email": "customer@example.com",
                "amount": 125,
                "token": "tok_live_super_secret",
                "nested": {
                    "authorization": "Bearer live-token",
                    "note": "do not leak me",
                },
            },
        },
        queue="payments",
        reason="worker failed",
    )

    entries = viewer.list_entries()
    assert len(entries) == 1
    serialized = json.dumps(entries[0], sort_keys=True)

    assert "tok_live_super_secret" not in serialized
    assert "Bearer live-token" not in serialized
    assert "customer@example.com" not in serialized
    assert "do not leak me" not in serialized
    assert "<redacted>" in serialized
    assert entries[0]["raw_payload_available"] is True


def test_raw_dead_letter_access_requires_reason_and_records_audit():
    viewer = DeadLetterQueueViewer()
    entry_id = viewer.record(
        {"id": "task-2", "payload": {"password": "p@ssw0rd"}},
        reason="exhausted retries",
    )

    with pytest.raises(ValueError):
        viewer.get_raw_entry(entry_id, actor="operator@example.com", reason="")

    raw_entry = viewer.get_raw_entry(
        entry_id,
        actor="operator@example.com",
        reason="debug failed payment retry",
    )

    assert raw_entry["task"]["payload"]["password"] == "p@ssw0rd"
    audit_log = viewer.audit_log()
    assert len(audit_log) == 1
    assert audit_log[0]["entry_id"] == entry_id
    assert audit_log[0]["actor"] == "operator@example.com"
    assert audit_log[0]["reason"] == "debug failed payment retry"
    assert "accessed_at" in audit_log[0]
    assert "payload" not in audit_log[0]


def test_scheduler_records_redacted_dead_letter_after_retry_exhaustion():
    scheduler = TaskScheduler()
    scheduler.enqueue(
        {
            "type": "webhook",
            "payload": {"secret": "sk_live_123", "body": "hidden"},
        }
    )

    result = True
    for _ in range(3):
        task = asyncio.run(scheduler.dequeue())
        result = scheduler.fail(task["id"], reason="handler failed")

    assert result is False
    entries = scheduler.list_dead_letters()
    assert len(entries) == 1

    serialized = json.dumps(entries[0], sort_keys=True)
    assert "sk_live_123" not in serialized
    assert "hidden" not in serialized
    assert entries[0]["retries"] == 3
