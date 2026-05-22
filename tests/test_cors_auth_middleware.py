from fastapi.testclient import TestClient

from src.api.server import create_app


def test_cors_preflight_is_allowed_without_bearer_token():
    client = TestClient(create_app())

    response = client.options(
        "/api/v2/agents",
        headers={
            "Origin": "https://console.example",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] in {
        "*",
        "https://console.example",
    }


def test_real_options_request_without_auth_is_rejected():
    client = TestClient(create_app())

    response = client.options("/api/v2/agents")

    assert response.status_code == 401
    assert response.text == "Unauthorized"


def test_non_options_request_without_auth_is_still_rejected():
    client = TestClient(create_app())

    response = client.get("/api/v2/agents")

    assert response.status_code == 401
    assert response.text == "Unauthorized"


def test_authorized_request_still_reaches_handler():
    client = TestClient(create_app())

    response = client.get(
        "/api/v2/agents",
        headers={"Authorization": "Bearer test-token"},
    )

    assert response.status_code == 200
    assert response.json() == {"agents": []}
