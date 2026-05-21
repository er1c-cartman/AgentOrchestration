"""Regression coverage for API documentation authentication."""

import time

from fastapi.testclient import TestClient

from src.api.auth import (
    DOCS_READ_SCOPE,
    WORKSPACE_READER_ROLE,
    make_claims_token,
)
from src.api.server import create_app


def auth_headers(**claims):
    payload = {
        "sub": "docs-user",
        "scopes": [DOCS_READ_SCOPE],
        "workspace_roles": [WORKSPACE_READER_ROLE],
        "exp": time.time() + 3600,
    }
    payload.update(claims)
    return {"Authorization": f"Bearer {make_claims_token(payload)}"}


def test_openapi_schema_requires_bearer_auth():
    client = TestClient(create_app())

    for path in ("/openapi.json", "/api/openapi.json"):
        response = client.get(path)

        assert response.status_code == 401
        assert response.text == "Unauthorized"


def test_openapi_schema_allows_bearer_auth():
    client = TestClient(create_app())

    for path in ("/openapi.json", "/api/openapi.json"):
        response = client.get(path, headers=auth_headers())

        assert response.status_code == 200
        assert "/api/v2/agents" in response.json()["paths"]


def test_docs_and_redoc_require_bearer_auth():
    client = TestClient(create_app())

    for path in ("/api/docs", "/api/redoc"):
        response = client.get(path)

        assert response.status_code == 401
        assert response.text == "Unauthorized"


def test_docs_and_redoc_allow_bearer_auth():
    client = TestClient(create_app())

    for path in ("/api/docs", "/api/redoc"):
        response = client.get(path, headers=auth_headers())

        assert response.status_code == 200
        assert "text/html" in response.headers["content-type"]


def test_blank_bearer_token_is_rejected_for_schema():
    client = TestClient(create_app())

    response = client.get(
        "/openapi.json",
        headers={"Authorization": "Bearer "},
    )

    assert response.status_code == 401
    assert response.text == "Unauthorized"


def test_stale_docs_token_is_rejected():
    client = TestClient(create_app())

    response = client.get(
        "/api/openapi.json",
        headers=auth_headers(exp=time.time() - 1),
    )

    assert response.status_code == 401
    assert response.text == "Unauthorized"


def test_revoked_docs_token_is_rejected():
    client = TestClient(create_app())

    response = client.get(
        "/api/openapi.json",
        headers=auth_headers(revoked=True),
    )

    assert response.status_code == 401
    assert response.text == "Unauthorized"


def test_insufficient_scope_is_rejected_for_docs():
    client = TestClient(create_app())

    response = client.get(
        "/api/openapi.json",
        headers=auth_headers(scopes=["api:read"]),
    )

    assert response.status_code == 401
    assert response.text == "Unauthorized"


def test_insufficient_workspace_role_is_rejected_for_docs():
    client = TestClient(create_app())

    response = client.get(
        "/api/openapi.json",
        headers=auth_headers(workspace_roles=["workspace:guest"]),
    )

    assert response.status_code == 401
    assert response.text == "Unauthorized"


def test_health_remains_public():
    client = TestClient(create_app())

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_token_route_keeps_auth_exemption():
    client = TestClient(create_app())

    response = client.post("/api/v2/auth/token")

    assert response.status_code == 404
