import time

from fastapi.testclient import TestClient

from src.api.run_details import run_detail_store
from src.api.server import create_app


AUTH_HEADERS = {"Authorization": "Bearer test-token", "X-Workspace-ID": "ws-1"}


def _client():
    run_detail_store.reset()
    now = time.time()
    run_detail_store.seed(
        {
            "id": "run_safe_123",
            "workspace_id": "ws-1",
            "status": "completed",
            "task_id": "task-1",
            "agent_id": "agent-1",
            "created_at": now,
            "updated_at": now,
            "admin_notes": "contains operator-only routing notes",
            "internal_trace": {"worker": "private-worker", "host": "internal"},
            "scheduler_attempts": 2,
            "raw_payload": {"secret": "must-not-leak"},
        }
    )
    return TestClient(create_app())


def test_public_run_detail_filters_admin_only_fields():
    client = _client()

    response = client.get("/api/v2/runs/run_safe_123", headers=AUTH_HEADERS)

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == "run_safe_123"
    assert body["workspace_id"] == "ws-1"
    assert "admin_notes" not in body
    assert "internal_trace" not in body
    assert "scheduler_attempts" not in body
    assert "raw_payload" not in body


def test_admin_run_detail_requires_admin_before_lookup():
    client = _client()
    run_detail_store.lookup_count = 0

    response = client.get(
        "/api/v2/admin/runs/run_safe_123",
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Admin privileges required"
    assert run_detail_store.lookup_count == 0


def test_run_detail_requires_auth_before_lookup():
    client = _client()
    run_detail_store.lookup_count = 0

    response = client.get(
        "/api/v2/runs/run_safe_123",
        headers={"X-Workspace-ID": "ws-1"},
    )

    assert response.status_code == 401
    assert run_detail_store.lookup_count == 0


def test_admin_run_detail_returns_admin_model_for_admins():
    client = _client()
    headers = {**AUTH_HEADERS, "X-Admin": "true"}

    response = client.get("/api/v2/admin/runs/run_safe_123", headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert body["admin_notes"] == "contains operator-only routing notes"
    assert body["internal_trace"] == {
        "worker": "private-worker",
        "host": "internal",
    }
    assert body["scheduler_attempts"] == 2
    assert "raw_payload" not in body


def test_malformed_run_id_fails_before_lookup():
    client = _client()
    run_detail_store.lookup_count = 0

    response = client.get("/api/v2/runs/not-a-run", headers=AUTH_HEADERS)

    assert response.status_code == 422
    assert response.json()["detail"] == "Malformed run id"
    assert run_detail_store.lookup_count == 0


def test_workspace_mismatch_hides_run():
    client = _client()
    headers = {"Authorization": "Bearer test-token", "X-Workspace-ID": "ws-2"}

    response = client.get("/api/v2/runs/run_safe_123", headers=headers)

    assert response.status_code == 404
    assert response.json()["detail"] == "Run not found"
