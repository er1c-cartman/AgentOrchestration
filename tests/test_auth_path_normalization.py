from fastapi.testclient import TestClient

from src.api.middleware import AuthMiddleware
from src.api.server import create_app


def test_trailing_slash_protected_route_requires_auth_before_redirect():
    client = TestClient(create_app(), follow_redirects=False)

    response = client.get("/api/v2/agents/")

    assert response.status_code == 401
    assert response.text == "Unauthorized"


def test_repeated_slash_protected_route_requires_auth():
    client = TestClient(create_app(), follow_redirects=False)

    response = client.get("/api/v2//agents")

    assert response.status_code == 401
    assert response.text == "Unauthorized"


def test_encoded_slash_protected_route_requires_auth():
    client = TestClient(create_app(), follow_redirects=False)

    response = client.get("/api%2Fv2%2Fagents")

    assert response.status_code == 401
    assert response.text == "Unauthorized"


def test_auth_token_path_remains_exempt_after_normalization():
    assert not AuthMiddleware._is_protected_api_path("/api/v2/auth/token/")
