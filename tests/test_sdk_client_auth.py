import json

import pytest

from src.sdk import client as client_module
from src.sdk.client import OrchestratorClient


class FakeResponse:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def read(self):
        return json.dumps({"ok": True}).encode()


def test_missing_api_key_fails_before_request(monkeypatch):
    monkeypatch.delenv("AO_API_KEY", raising=False)

    with pytest.raises(ValueError, match="API key is required"):
        OrchestratorClient(base_url="https://orchestrator.example")


def test_blank_api_key_fails_before_request(monkeypatch):
    monkeypatch.delenv("AO_API_KEY", raising=False)

    with pytest.raises(ValueError, match="API key is required"):
        OrchestratorClient(
            base_url="https://orchestrator.example",
            api_key="  ",
        )


def test_environment_api_key_is_used_in_authorization_header(monkeypatch):
    requests = []

    def fake_urlopen(request):
        requests.append(request)
        return FakeResponse()

    monkeypatch.setattr(client_module, "urlopen", fake_urlopen)
    monkeypatch.setenv("AO_API_KEY", "env-key")
    client = OrchestratorClient(base_url="https://orchestrator.example")

    assert client.list_agents() == {"ok": True}

    assert requests[0].get_header("Authorization") == "Bearer env-key"
