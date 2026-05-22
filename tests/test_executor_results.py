import asyncio
import json
import math

from src.agent.executor import AgentExecutor


def test_executor_records_json_serializable_results():
    async def handler(agent_id, task):
        return {"ok": True, "items": [task["payload"]]}

    executor = AgentExecutor()
    execution_id = asyncio.run(
        executor.execute("agent-1", {"id": "task-1", "payload": 3}, handler)
    )

    result = executor.get_result(execution_id)
    assert result["result"] == {"ok": True, "items": [3]}
    json.dumps(result, allow_nan=False)


def test_executor_rejects_non_json_serializable_results():
    async def handler(agent_id, task):
        return {"bad": {"set-values"}}

    executor = AgentExecutor()
    execution_id = asyncio.run(
        executor.execute("agent-1", {"id": "task-2"}, handler)
    )

    result = executor.get_result(execution_id)
    assert result["execution_id"] == execution_id
    assert result["agent_id"] == "agent-1"
    assert result["task_id"] == "task-2"
    assert result["error_type"] == "ResultSerializationError"
    assert "not JSON serializable" in result["error"]
    assert "result" not in result
    json.dumps(result, allow_nan=False)


def test_executor_rejects_nan_results():
    async def handler(agent_id, task):
        return {"score": math.nan}

    executor = AgentExecutor()
    execution_id = asyncio.run(
        executor.execute("agent-1", {"id": "task-3"}, handler)
    )

    result = executor.get_result(execution_id)
    assert result["error_type"] == "ResultSerializationError"
    assert "result" not in result


def test_executor_clears_active_tasks_after_serialization_failure():
    async def handler(agent_id, task):
        return object()

    executor = AgentExecutor()
    execution_id = asyncio.run(
        executor.execute("agent-1", {"id": "task-4"}, handler)
    )

    assert executor.get_result(execution_id)["error_type"] == (
        "ResultSerializationError"
    )
    assert executor._active_tasks == {}
