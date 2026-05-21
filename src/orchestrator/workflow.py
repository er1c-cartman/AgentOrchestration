"""Workflow Manager — Defines and executes multi-step agent workflows."""

import logging
import re
from collections.abc import Mapping
from enum import Enum
from typing import Any, Callable, Dict, List, Optional
from uuid import uuid4


logger = logging.getLogger(__name__)

TIMEOUT_UNITS = {
    "timeout_seconds": 1.0,
    "timeout_ms": 0.001,
    "timeout_milliseconds": 0.001,
    "timeout_minutes": 60.0,
}
TIMEOUT_TEXT_PATTERN = re.compile(
    r"^\s*(\d+(?:\.\d+)?)\s*(ms|s|sec|secs|m|min|mins)?\s*$"
)
TIMEOUT_TEXT_UNITS = {
    None: 1.0,
    "s": 1.0,
    "sec": 1.0,
    "secs": 1.0,
    "ms": 0.001,
    "m": 60.0,
    "min": 60.0,
    "mins": 60.0,
}


class WorkflowDefinitionError(ValueError):
    """Raised when a workflow definition is rejected before registration."""

    def __init__(self, scope: str, reason: str):
        self.scope = scope
        self.reason = reason
        super().__init__(f"{scope} definition failed validation: {reason}")


def _reject_definition(scope: str, reason: str, field_count: int) -> None:
    logger.warning(
        "Rejected %s workflow definition: reason=%s field_count=%s",
        scope,
        reason,
        field_count,
    )
    raise WorkflowDefinitionError(scope, reason)


def _coerce_timeout_value(
    value: Any,
    unit_multiplier: float,
    scope: str,
) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        _reject_definition(scope, "invalid_timeout_value", 1)
    seconds = float(value) * unit_multiplier
    if seconds <= 0:
        _reject_definition(scope, "non_positive_timeout", 1)
    return int(seconds)


def parse_timeout_seconds(
    definition: Dict[str, Any],
    default: int = 300,
    scope: str = "workflow",
) -> int:
    """Parse one timeout unit from a workflow definition."""

    if not isinstance(definition, Mapping):
        _reject_definition(scope, "not_mapping", 0)

    generic_present = definition.get("timeout") is not None
    explicit_fields = [
        field
        for field in TIMEOUT_UNITS
        if definition.get(field) is not None
    ]
    if generic_present and explicit_fields:
        _reject_definition(
            scope,
            "conflicting_timeout_units",
            len(explicit_fields) + 1,
        )
    if len(explicit_fields) > 1:
        _reject_definition(
            scope,
            "conflicting_timeout_units",
            len(explicit_fields),
        )

    if explicit_fields:
        field = explicit_fields[0]
        return _coerce_timeout_value(
            definition[field],
            TIMEOUT_UNITS[field],
            scope,
        )

    timeout = definition.get("timeout")
    if timeout is None:
        return default
    if isinstance(timeout, Mapping):
        nested_fields = [
            field
            for field in TIMEOUT_UNITS
            if timeout.get(field.removeprefix("timeout_")) is not None
        ]
        if len(nested_fields) != 1:
            reason = (
                "missing_timeout_unit"
                if not nested_fields
                else "conflicting_timeout_units"
            )
            _reject_definition(scope, reason, len(nested_fields))
        field = nested_fields[0]
        nested_key = field.removeprefix("timeout_")
        return _coerce_timeout_value(
            timeout[nested_key],
            TIMEOUT_UNITS[field],
            scope,
        )
    if isinstance(timeout, str):
        match = TIMEOUT_TEXT_PATTERN.match(timeout)
        if not match:
            _reject_definition(scope, "invalid_timeout_value", 1)
        amount, unit = match.groups()
        return _coerce_timeout_value(
            float(amount),
            TIMEOUT_TEXT_UNITS[unit],
            scope,
        )
    return _coerce_timeout_value(timeout, 1.0, scope)


class StepStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


class WorkflowStep:
    def __init__(
        self,
        name: str,
        handler: Callable,
        retries: int = 0,
        timeout: int = 300,
    ):
        self.id = str(uuid4())
        self.name = name
        self.handler = handler
        self.retries = retries
        self.timeout = timeout
        self.status = StepStatus.PENDING
        self.result: Any = None
        self.error: Optional[str] = None


class Workflow:
    def __init__(self, name: str, description: str = ""):
        self.id = str(uuid4())
        self.name = name
        self.description = description
        self.steps: List[WorkflowStep] = []
        self._step_map: Dict[str, WorkflowStep] = {}
        self.status = StepStatus.PENDING

    def add_step(self, step: WorkflowStep) -> "Workflow":
        self.steps.append(step)
        self._step_map[step.id] = step
        return self

    def get_step(self, step_id: str) -> Optional[WorkflowStep]:
        return self._step_map.get(step_id)


class WorkflowManager:
    def __init__(self):
        self._workflows: Dict[str, Workflow] = {}
        self._definition_rejection_audit: List[Dict[str, str]] = []

    def create_workflow(self, name: str, description: str = "") -> Workflow:
        workflow = Workflow(name, description)
        self._workflows[workflow.id] = workflow
        return workflow

    def create_workflow_from_definition(
        self,
        definition: Dict[str, Any],
        handlers: Optional[Dict[str, Callable]] = None,
    ) -> Workflow:
        try:
            workflow_timeout = parse_timeout_seconds(
                definition,
                scope="workflow",
            )
            workflow = Workflow(
                definition.get("name", "workflow"),
                definition.get("description", ""),
            )
            for step_definition in definition.get("steps", []):
                step_timeout = parse_timeout_seconds(
                    step_definition,
                    default=workflow_timeout,
                    scope="workflow-step",
                )
                handler_name = step_definition.get("handler")
                handler = (handlers or {}).get(handler_name, lambda: None)
                workflow.add_step(
                    WorkflowStep(
                        step_definition.get("name", "step"),
                        handler,
                        timeout=step_timeout,
                    )
                )
        except WorkflowDefinitionError as exc:
            self._definition_rejection_audit.append(
                {
                    "scope": exc.scope,
                    "reason": exc.reason,
                    "decision": "rejected",
                }
            )
            raise

        self._workflows[workflow.id] = workflow
        return workflow

    def definition_rejection_audit(self) -> List[Dict[str, str]]:
        return list(self._definition_rejection_audit)

    def get_workflow(self, workflow_id: str) -> Optional[Workflow]:
        return self._workflows.get(workflow_id)

    def list_workflows(self) -> List[Workflow]:
        return list(self._workflows.values())

    def delete_workflow(self, workflow_id: str) -> bool:
        return self._workflows.pop(workflow_id, None) is not None

    def execute_workflow(self, workflow_id: str) -> bool:
        workflow = self._workflows.get(workflow_id)
        if not workflow:
            return False

        workflow.status = StepStatus.RUNNING
        for step in workflow.steps:
            step.status = StepStatus.RUNNING
            try:
                result = step.handler()
                step.result = result
                step.status = StepStatus.COMPLETED
            except Exception as e:
                step.error = str(e)
                step.status = StepStatus.FAILED
                workflow.status = StepStatus.FAILED
                return False

        workflow.status = StepStatus.COMPLETED
        return True

# 2019-03-27T19:58:07 update

# 2019-05-09T09:42:56 update

# 2019-12-03T10:07:42 update

# 2020-01-16T18:43:28 update

# 2020-03-20T10:40:15 update

# 2020-04-17T15:36:50 update

# 2020-05-04T14:44:01 update

# 2020-06-16T13:17:31 update

# 2020-08-05T17:00:24 update

# 2020-09-04T08:29:23 update

# 2020-09-09T17:52:02 update

# 2020-10-23T10:57:44 update

# 2020-12-05T20:55:47 update

# 2021-01-15T19:23:40 update

# 2021-02-03T20:43:12 update

# 2021-03-16T12:26:47 update

# 2021-04-20T14:33:28 update

# 2021-10-14T15:03:32 update

# 2021-10-21T17:24:55 update

# 2021-11-16T17:01:08 update

# 2021-11-22T09:51:21 update

# 2021-12-21T16:15:47 update

# 2022-03-23T16:52:27 update

# 2022-12-21T09:25:50 update

# 2023-01-09T09:55:25 update

# 2023-01-13T11:06:15 update

# 2023-01-26T11:00:59 update

# 2023-02-23T08:56:54 update

# 2023-05-17T08:07:16 update

# 2023-06-06T17:09:34 update

# 2023-06-13T10:35:28 update

# 2023-08-24T20:36:06 update

# 2023-10-30T19:10:13 update

# 2024-01-02T08:27:25 update

# 2024-01-24T12:13:15 update

# 2024-02-08T13:35:49 update

# 2024-05-07T16:09:24 update

# 2024-05-11T09:48:46 update

# 2024-05-21T19:25:41 update

# 2024-06-05T12:00:30 update

# 2024-06-25T09:40:26 update

# 2024-09-17T13:49:39 update

# 2024-10-14T17:39:35 update

# 2024-11-27T20:14:35 update

# 2024-12-25T19:31:41 update

# 2025-01-16T13:15:09 update

# 2025-02-05T14:06:59 update

# 2025-02-17T20:55:11 update

# 2025-04-30T19:36:53 update

# 2025-07-17T10:14:40 update

# 2025-08-29T12:13:15 update

# 2025-09-03T13:51:11 update

# 2025-09-19T16:08:24 update

# 2025-11-27T08:38:12 update

# 2026-01-27T13:23:38 update

# 2026-01-28T11:22:50 update
