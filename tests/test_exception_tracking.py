import asyncio
import json
import logging
import sys

from src.agent.executor import AgentExecutor
from src.common.exception_tracking import (
    ExceptionTracker,
    sanitize_exception_context,
)
from src.common.logging import StructuredFormatter


RAW_SECRET = "customer-token-abc"


def test_nested_exception_context_drops_raw_payloads_and_locals():
    event = sanitize_exception_context(
        {
            "task": {
                "id": "task-123",
                "payload": {"token": RAW_SECRET, "prompt": "do private work"},
            },
            "locals": {
                "raw_payload": {"password": "secret"},
                "temporary_value": RAW_SECRET,
            },
        },
        error=RuntimeError("handler failed"),
    )

    encoded = json.dumps(event, sort_keys=True)
    assert event["task_id"] == "task-123"
    assert event["error_class"] == "RuntimeError"
    assert event["sanitized"] is True
    assert event["dropped_field_count"] >= 2
    assert RAW_SECRET not in encoded
    assert "prompt" not in encoded
    assert "raw_payload" not in encoded


def test_exception_tracker_preserves_lookup_keys_only():
    tracker = ExceptionTracker()
    event = tracker.capture_exception(
        ValueError("bad payload secret"),
        {
            "task_id": "task-lookup",
            "payload": {"secret": RAW_SECRET},
            "locals": {"payload": {"secret": RAW_SECRET}},
        },
        agent_id="agent-1",
        execution_id="exec-1",
    )

    assert event == tracker.events()[0]
    assert event["task_id"] == "task-lookup"
    assert event["agent_id"] == "agent-1"
    assert event["execution_id"] == "exec-1"
    assert event["error_class"] == "ValueError"
    assert RAW_SECRET not in json.dumps(event)


def test_structured_formatter_uses_sanitized_exception_context():
    formatter = StructuredFormatter()

    try:
        raise RuntimeError(f"raw {RAW_SECRET}")
    except RuntimeError:
        record = logging.getLogger("test").makeRecord(
            "test",
            logging.ERROR,
            __file__,
            10,
            "worker failed",
            args=(),
            exc_info=sys.exc_info(),
            extra={
                "exception_context": {
                    "task": {
                        "id": "task-log",
                        "payload": {"secret": RAW_SECRET},
                    },
                    "locals": {"payload": {"secret": RAW_SECRET}},
                },
            },
        )

    rendered = formatter.format(record)
    payload = json.loads(rendered)
    assert payload["exception"]["task_id"] == "task-log"
    assert payload["exception"]["error_class"] == "RuntimeError"
    assert RAW_SECRET not in rendered
    assert "payload" not in rendered


def test_agent_executor_exception_events_do_not_store_task_payload():
    tracker = ExceptionTracker()
    executor = AgentExecutor(exception_tracker=tracker)
    task = {
        "id": "task-exec",
        "payload": {"secret": RAW_SECRET},
    }

    async def handler(agent_id, task_payload):
        raise RuntimeError(f"failed with {task_payload['payload']['secret']}")

    execution_id = asyncio.run(executor.execute("agent-1", task, handler))

    result = executor.get_result(execution_id)
    events = tracker.events()
    assert result == {"error_class": "RuntimeError", "task_id": "task-exec"}
    assert events[0]["task_id"] == "task-exec"
    assert events[0]["error_class"] == "RuntimeError"
    assert RAW_SECRET not in json.dumps(result)
    assert RAW_SECRET not in json.dumps(events)
