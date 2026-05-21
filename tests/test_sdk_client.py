import json

from src.sdk import client as client_module
from src.sdk.client import OrchestratorClient


class FakeResponse:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def read(self):
        return json.dumps({"ok": True}).encode()


def capture_urls(monkeypatch):
    urls = []

    def fake_urlopen(request):
        urls.append(request.full_url)
        return FakeResponse()

    monkeypatch.setattr(client_module, "urlopen", fake_urlopen)
    return urls


class TestOrchestratorClientUrlBuilding:
    def test_constructor_strips_trailing_base_url_slashes(self):
        client = OrchestratorClient(
            base_url="https://orchestrator.example///",
            api_key="test-key",
        )

        assert client.base_url == "https://orchestrator.example"

    def test_request_does_not_create_double_slash_before_api_prefix(
        self,
        monkeypatch,
    ):
        urls = capture_urls(monkeypatch)
        client = OrchestratorClient(
            base_url="https://orchestrator.example/",
            api_key="test-key",
        )

        assert client.list_agents() == {"ok": True}

        assert urls == ["https://orchestrator.example/api/v2/agents"]

    def test_environment_base_url_is_normalized(self, monkeypatch):
        urls = capture_urls(monkeypatch)
        monkeypatch.setenv("AO_API_URL", "https://env.example///")
        client = OrchestratorClient(api_key="test-key")

        client.get_agent("agent-123")

        assert client.base_url == "https://env.example"
        assert urls == ["https://env.example/api/v2/agents/agent-123"]

    def test_path_without_leading_slash_is_joined_once(self, monkeypatch):
        urls = capture_urls(monkeypatch)
        client = OrchestratorClient(
            base_url="https://orchestrator.example/",
            api_key="test-key",
        )

        client._request("GET", "agents")

        assert urls == ["https://orchestrator.example/api/v2/agents"]

    def test_query_string_paths_remain_canonical(self, monkeypatch):
        urls = capture_urls(monkeypatch)
        client = OrchestratorClient(
            base_url="https://orchestrator.example/",
            api_key="test-key",
        )

        client.list_agents(status="running")

        assert urls == [
            "https://orchestrator.example/api/v2/agents?status=running"
        ]
