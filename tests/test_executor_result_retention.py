import asyncio

import pytest

from src.agent.executor import AgentExecutor


async def _run_task(executor, task_id):
    async def handler(agent_id, task):
        return {"task": task["id"]}

    return await executor.execute("agent-1", {"id": task_id}, handler)


def test_executor_keeps_only_max_results():
    executor = AgentExecutor(max_results=2)

    first_id = asyncio.run(_run_task(executor, "task-1"))
    second_id = asyncio.run(_run_task(executor, "task-2"))
    third_id = asyncio.run(_run_task(executor, "task-3"))

    assert executor.get_result(first_id) is None
    assert executor.get_result(second_id)["task_id"] == "task-2"
    assert executor.get_result(third_id)["task_id"] == "task-3"
    assert len(executor._results) == 2


def test_executor_result_retention_also_bounds_failures():
    async def bad_handler(agent_id, task):
        raise RuntimeError(task["id"])

    executor = AgentExecutor(max_results=1)
    first_id = asyncio.run(
        executor.execute("agent-1", {"id": "task-1"}, bad_handler)
    )
    second_id = asyncio.run(
        executor.execute("agent-1", {"id": "task-2"}, bad_handler)
    )

    assert executor.get_result(first_id) is None
    assert executor.get_result(second_id)["error"] == "task-2"
    assert len(executor._results) == 1


def test_executor_result_ttl_prunes_old_entries():
    executor = AgentExecutor(max_results=10, result_ttl_seconds=0)
    execution_id = asyncio.run(_run_task(executor, "task-1"))

    assert executor.get_result(execution_id) is None
    assert executor._results == {}


def test_executor_rejects_invalid_result_limit():
    with pytest.raises(ValueError, match="max_results"):
        AgentExecutor(max_results=0)
