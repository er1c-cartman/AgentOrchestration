import asyncio

import pytest

from src.agent.executor import AgentExecutor


async def _successful_handler(agent_id, task):
    return {"agent_id": agent_id, "task_id": task["id"]}


class TestAgentExecutor:
    def test_accepts_positive_max_concurrent(self):
        executor = AgentExecutor(max_concurrent=2)

        assert executor.max_concurrent == 2

    @pytest.mark.parametrize("max_concurrent", [0, -1])
    def test_rejects_non_positive_max_concurrent(self, max_concurrent):
        with pytest.raises(ValueError, match="greater than zero"):
            AgentExecutor(max_concurrent=max_concurrent)

    @pytest.mark.parametrize("max_concurrent", [True, False, 1.5, "3", None])
    def test_rejects_non_integer_max_concurrent(self, max_concurrent):
        with pytest.raises(TypeError, match="positive integer"):
            AgentExecutor(max_concurrent=max_concurrent)

    def test_valid_limit_still_allows_execution(self):
        async def run():
            executor = AgentExecutor(max_concurrent=1)
            execution_id = await executor.execute(
                "agent-1",
                {"id": "task-1"},
                _successful_handler,
            )
            return executor.get_result(execution_id)

        result = asyncio.run(run())

        assert result["agent_id"] == "agent-1"
        assert result["task_id"] == "task-1"
        assert result["result"] == {"agent_id": "agent-1", "task_id": "task-1"}
