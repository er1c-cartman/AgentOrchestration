import logging

import pytest

from src.orchestrator.workflow import (
    StepStatus,
    WorkflowManager,
    WorkflowMetadataError,
    WorkflowStep,
    validate_user_metadata,
)


def test_workflow_rejects_reserved_metadata_before_registration(caplog):
    manager = WorkflowManager()

    with caplog.at_level(logging.WARNING), pytest.raises(
        WorkflowMetadataError
    ) as exc:
        manager.create_workflow(
            "bad-workflow",
            metadata={"status": "private-runtime-state"},
        )

    assert exc.value.reason == "reserved_key"
    assert manager.list_workflows() == []
    assert manager.metadata_rejection_audit() == [
        {"scope": "workflow", "reason": "reserved_key", "decision": "rejected"}
    ]
    assert "private-runtime-state" not in caplog.text


def test_step_metadata_rejection_preserves_lifecycle_state():
    manager = WorkflowManager()
    workflow = manager.create_workflow(
        "safe-workflow",
        metadata={"owner": "platform"},
    )
    workflow.status = StepStatus.RUNNING
    step = WorkflowStep(
        "safe-step",
        lambda: "ok",
        metadata={"owner": "runtime"},
    )
    step.metadata["status"] = "completed"

    with pytest.raises(WorkflowMetadataError):
        workflow.add_step(step)

    assert workflow.status is StepStatus.RUNNING
    assert workflow.steps == []
    assert workflow.get_step(step.id) is None
    assert step.status is StepStatus.PENDING


def test_valid_workflow_and_step_metadata_are_copied_and_executable():
    manager = WorkflowManager()
    workflow_metadata = {"owner": "platform"}
    step_metadata = {"purpose": "regression"}
    workflow = manager.create_workflow(
        "safe-workflow",
        metadata=workflow_metadata,
    )
    step = WorkflowStep("safe-step", lambda: "ok", metadata=step_metadata)

    workflow_metadata["owner"] = "changed"
    step_metadata["purpose"] = "changed"
    workflow.add_step(step)

    assert workflow.metadata == {"owner": "platform"}
    assert step.metadata == {"purpose": "regression"}
    assert manager.execute_workflow(workflow.id)
    assert workflow.status is StepStatus.COMPLETED
    assert step.status is StepStatus.COMPLETED
    assert step.result == "ok"


@pytest.mark.parametrize(
    ("metadata", "reason"),
    (
        ({"_internal": "value"}, "reserved_prefix"),
        ({"ao:state": "value"}, "reserved_prefix"),
        ({"owner": "one", " Owner ": "two"}, "duplicate_key"),
        ({1: "not-string"}, "non_string_key"),
        ({"  ": "blank"}, "blank_key"),
    ),
)
def test_metadata_validator_rejects_policy_violations(metadata, reason):
    with pytest.raises(WorkflowMetadataError) as exc:
        validate_user_metadata(metadata)

    assert exc.value.reason == reason
