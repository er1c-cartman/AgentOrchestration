import pytest

from src.orchestrator.webhooks import (
    WebhookDeliveryService,
    WebhookRegistry,
    WebhookValidationError,
    shape_public_payload,
)


def test_production_registration_rejects_non_https_before_persisting():
    registry = WebhookRegistry(environment="production")

    with pytest.raises(WebhookValidationError, match="HTTPS"):
        registry.register_endpoint(
            workspace_id="workspace-a",
            url="http://hooks.example.test/a",
        )

    assert registry.endpoints == {}


def test_non_production_registration_allows_http_endpoint():
    registry = WebhookRegistry(environment="development")

    endpoint = registry.register_endpoint(
        workspace_id="workspace-a",
        url="http://localhost:8080/hook",
    )

    assert endpoint.url == "http://localhost:8080/hook"


def test_delivery_shapes_payload_and_retries_idempotently():
    registry = WebhookRegistry()
    endpoint = registry.register_endpoint(
        workspace_id="workspace-a",
        url="https://hooks.example.test/a",
    )
    service = WebhookDeliveryService(registry)
    callbacks = []

    payload = {
        "run_id": "public-run-id",
        "result": {"ok": True, "internal_retry_state": {"attempt": 1}},
        "run_metadata": {"worker": "internal"},
        "_trace": "private",
        "items": [{"name": "visible", "token": "private"}],
    }
    first = service.deliver(
        endpoint_id=endpoint.endpoint_id,
        workspace_id="workspace-a",
        event_type="run.completed",
        payload=payload,
        idempotency_key="delivery-1",
        callback=callbacks.append,
    )
    second = service.deliver(
        endpoint_id=endpoint.endpoint_id,
        workspace_id="workspace-a",
        event_type="run.completed",
        payload={"different": True},
        idempotency_key="delivery-1",
        callback=callbacks.append,
    )

    assert first == second
    assert first.status == "delivered"
    assert len(callbacks) == 1
    assert callbacks[0] == first.public_payload
    assert callbacks[0]["data"] == {
        "run_id": "public-run-id",
        "result": {"ok": True},
        "items": [{"name": "visible"}],
    }


def test_workspace_mismatch_rejects_delivery_before_callback():
    registry = WebhookRegistry()
    endpoint = registry.register_endpoint(
        workspace_id="workspace-a",
        url="https://hooks.example.test/a",
    )
    service = WebhookDeliveryService(registry)
    callbacks = []

    record = service.deliver(
        endpoint_id=endpoint.endpoint_id,
        workspace_id="workspace-b",
        event_type="run.completed",
        payload={"status": "ok"},
        idempotency_key="delivery-2",
        callback=callbacks.append,
    )

    assert record.status == "rejected"
    assert record.reason == "workspace_mismatch"
    assert record.public_payload == {}
    assert callbacks == []


def test_disabled_or_rotated_endpoint_rejects_delivery_before_callback():
    registry = WebhookRegistry()
    endpoint = registry.register_endpoint(
        workspace_id="workspace-a",
        url="https://hooks.example.test/a",
    )
    service = WebhookDeliveryService(registry)
    callbacks = []

    registry.set_enabled(endpoint.endpoint_id, False)
    disabled = service.deliver(
        endpoint_id=endpoint.endpoint_id,
        workspace_id="workspace-a",
        event_type="run.completed",
        payload={"status": "ok"},
        idempotency_key="delivery-disabled",
        callback=callbacks.append,
    )
    registry.set_enabled(endpoint.endpoint_id, True)
    rotated = registry.rotate_secret(endpoint.endpoint_id)
    stale = service.deliver(
        endpoint_id=endpoint.endpoint_id,
        workspace_id="workspace-a",
        event_type="run.completed",
        payload={"status": "ok"},
        idempotency_key="delivery-rotated",
        callback=callbacks.append,
        expected_secret_version=rotated.secret_version - 1,
    )

    assert disabled.reason == "endpoint_disabled"
    assert stale.reason == "endpoint_secret_rotated"
    assert callbacks == []


def test_shape_public_payload_removes_internal_keys_recursively():
    assert shape_public_payload(
        {
            "safe": [{"name": "kept", "secret": "dropped"}],
            "debug_context": {"dropped": True},
            "_trace": "dropped",
        }
    ) == {"safe": [{"name": "kept"}]}
