import logging

import pytest

from src.orchestrator.workflow import (
    StepStatus,
    WorkflowDefinitionError,
    WorkflowManager,
    parse_timeout_seconds,
)


def test_reject_conflicting_workflow_timeout_units_before_registration(caplog):
    manager = WorkflowManager()

    with caplog.at_level(logging.WARNING), pytest.raises(
        WorkflowDefinitionError
    ) as exc:
        manager.create_workflow_from_definition(
            {
                "name": "bad-workflow",
                "timeout_seconds": 10,
                "timeout_ms": 500,
            }
        )

    assert exc.value.reason == "conflicting_timeout_units"
    assert manager.list_workflows() == []
    assert manager.definition_rejection_audit() == [
        {
            "scope": "workflow",
            "reason": "conflicting_timeout_units",
            "decision": "rejected",
        }
    ]
    assert "bad-workflow" not in caplog.text


def test_reject_conflicting_step_timeout_units_preserves_lifecycle_state():
    manager = WorkflowManager()
    existing = manager.create_workflow("already-running")
    existing.status = StepStatus.RUNNING

    with pytest.raises(WorkflowDefinitionError) as exc:
        manager.create_workflow_from_definition(
            {
                "name": "bad-workflow",
                "timeout": "30s",
                "steps": [
                    {
                        "name": "bad-step",
                        "timeout": "5s",
                        "timeout_minutes": 1,
                    }
                ],
            }
        )

    assert exc.value.reason == "conflicting_timeout_units"
    assert existing.status is StepStatus.RUNNING
    assert manager.list_workflows() == [existing]


def test_valid_timeout_units_are_parsed_and_inherited():
    manager = WorkflowManager()
    workflow = manager.create_workflow_from_definition(
        {
            "name": "safe-workflow",
            "timeout_minutes": 2,
            "steps": [
                {"name": "inherited"},
                {"name": "milliseconds", "timeout_ms": 2500},
                {"name": "text", "timeout": "3s"},
                {"name": "nested", "timeout": {"milliseconds": 1500}},
            ],
        }
    )

    assert [step.timeout for step in workflow.steps] == [120, 2, 3, 1]


@pytest.mark.parametrize(
    ("definition", "reason"),
    (
        (
            {"timeout": {"seconds": 3, "minutes": 1}},
            "conflicting_timeout_units",
        ),
        ({"timeout": {"hours": 1}}, "missing_timeout_unit"),
        ({"timeout": "five seconds"}, "invalid_timeout_value"),
        ({"timeout_seconds": 0}, "non_positive_timeout"),
        ({"timeout_seconds": True}, "invalid_timeout_value"),
    ),
)
def test_timeout_parser_rejects_invalid_definition(definition, reason):
    with pytest.raises(WorkflowDefinitionError) as exc:
        parse_timeout_seconds(definition)

    assert exc.value.reason == reason
