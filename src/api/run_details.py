"""Run detail service and response models."""

import re
from typing import Any, Dict, Optional

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field


RUN_ID_RE = re.compile(r"^run_[A-Za-z0-9][A-Za-z0-9_-]{2,63}$")


class RunDetailResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    workspace_id: str
    status: str
    task_id: Optional[str] = None
    agent_id: Optional[str] = None
    created_at: float
    updated_at: float


class AdminRunDetailResponse(RunDetailResponse):
    admin_notes: Optional[str] = None
    internal_trace: Dict[str, Any] = Field(default_factory=dict)
    scheduler_attempts: int = 0


class RunDetailStore:
    """Small in-memory backing store for API tests and local server use."""

    def __init__(self) -> None:
        self._runs: Dict[str, Dict[str, Any]] = {}
        self.lookup_count = 0

    def reset(self) -> None:
        self._runs.clear()
        self.lookup_count = 0

    def seed(self, run: Dict[str, Any]) -> None:
        self._runs[run["id"]] = dict(run)

    def get(self, run_id: str) -> Optional[Dict[str, Any]]:
        self.lookup_count += 1
        run = self._runs.get(run_id)
        return dict(run) if run is not None else None


class RunDetailService:
    def __init__(self, store: RunDetailStore) -> None:
        self.store = store

    def get_run_detail(
        self,
        run_id: str,
        *,
        workspace_id: str,
        include_admin_fields: bool = False,
        is_admin: bool = False,
    ) -> Dict[str, Any]:
        if not RUN_ID_RE.fullmatch(run_id):
            raise HTTPException(status_code=422, detail="Malformed run id")
        if not workspace_id:
            raise HTTPException(
                status_code=400,
                detail="Workspace id is required",
            )
        if include_admin_fields and not is_admin:
            raise HTTPException(
                status_code=403,
                detail="Admin privileges required",
            )

        run = self.store.get(run_id)
        if run is None or run.get("workspace_id") != workspace_id:
            raise HTTPException(status_code=404, detail="Run not found")

        if include_admin_fields:
            return run

        return {
            field: run[field]
            for field in RunDetailResponse.model_fields
            if field in run
        }


run_detail_store = RunDetailStore()
run_detail_service = RunDetailService(run_detail_store)
