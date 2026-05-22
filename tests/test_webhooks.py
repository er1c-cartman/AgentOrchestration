import pytest

from src.orchestrator.webhooks import (
    WebhookDeliveryService,
    WebhookRegistry,
    WebhookValidationError,
    shape_public_payload,
)


def test_registration_rejects_localhost_targets_by_default():
    registry = WebhookRegistry()

    for url in (
        "https://localhost/hooks",
        "https://service.localhost/hooks",
        "https://127.0.0.1/hooks",
        "https://[::1]/hooks",
        "https://10.0.0.5/hooks",
    ):
        with pytest.raises(WebhookValidationError):
            registry.register_endpoint(workspace_id="workspace-a", url=url)

    assert registry.endpoints == {}


def test_registration_allows_local_targets_only_when_explicit():
    registry = WebhookRegistry(allow_local_targets=True)

    endpoint = registry.register_endpoint(
        workspace_id="workspace-a",
        url="https://localhost/hooks",
    )

    assert endpoint.url == "https://localhost/hooks"
    assert endpoint.workspace_id == "workspace-a"


def test_valid_delivery_shapes_public_payload_and_is_idempotent():
    registry = WebhookRegistry()
    endpoint = registry.register_endpoint(
        workspace_id="workspace-a",
        url="https://hooks.example.com/events",
    )
    service = WebhookDeliveryService(registry)
    callbacks = []

    record = service.deliver(
        endpoint_id=endpoint.endpoint_id,
        workspace_id="workspace-a",
        event_type="run.completed",
        payload={
            "run_id": "run-1",
            "result": {"ok": True, "_trace": "hidden"},
            "token": "hidden",
            "items": [{"visible": 1, "secret": "hidden"}],
        },
        idempotency_key="delivery-1",
        callback=callbacks.append,
        expected_secret_version=1,
    )
    retry = service.deliver(
        endpoint_id=endpoint.endpoint_id,
        workspace_id="workspace-a",
        event_type="run.completed",
        payload={"run_id": "different"},
        idempotency_key="delivery-1",
        callback=callbacks.append,
        expected_secret_version=1,
    )

    assert retry is record
    assert record.status == "delivered"
    assert callbacks == [record.public_payload]
    assert record.public_payload == {
        "event": "run.completed",
        "workspace_id": "workspace-a",
        "data": {
            "run_id": "run-1",
            "result": {"ok": True},
            "items": [{"visible": 1}],
        },
    }


def test_rejected_delivery_is_idempotent_and_does_not_callback():
    registry = WebhookRegistry()
    endpoint = registry.register_endpoint(
        workspace_id="workspace-a",
        url="https://hooks.example.com/events",
        enabled=False,
    )
    service = WebhookDeliveryService(registry)
    callbacks = []

    record = service.deliver(
        endpoint_id=endpoint.endpoint_id,
        workspace_id="workspace-a",
        event_type="run.failed",
        payload={"run_id": "run-1"},
        idempotency_key="delivery-2",
        callback=callbacks.append,
    )
    retry = service.deliver(
        endpoint_id=endpoint.endpoint_id,
        workspace_id="workspace-a",
        event_type="run.failed",
        payload={"run_id": "run-1"},
        idempotency_key="delivery-2",
        callback=callbacks.append,
    )

    assert retry is record
    assert record.status == "rejected"
    assert record.reason == "endpoint_disabled"
    assert callbacks == []


def test_delivery_rejects_workspace_mismatch_and_rotated_secret():
    registry = WebhookRegistry()
    endpoint = registry.register_endpoint(
        workspace_id="workspace-a",
        url="https://hooks.example.com/events",
    )
    updated = registry.rotate_secret(endpoint.endpoint_id)
    service = WebhookDeliveryService(registry)

    workspace_record = service.deliver(
        endpoint_id=endpoint.endpoint_id,
        workspace_id="workspace-b",
        event_type="run.completed",
        payload={"run_id": "run-1"},
        idempotency_key="delivery-3",
    )
    secret_record = service.deliver(
        endpoint_id=endpoint.endpoint_id,
        workspace_id="workspace-a",
        event_type="run.completed",
        payload={"run_id": "run-1"},
        idempotency_key="delivery-4",
        expected_secret_version=updated.secret_version - 1,
    )

    assert workspace_record.status == "rejected"
    assert workspace_record.reason == "workspace_mismatch"
    assert secret_record.status == "rejected"
    assert secret_record.reason == "endpoint_secret_rotated"


def test_shape_public_payload_recursively_removes_internal_fields():
    assert shape_public_payload(
        {
            "visible": "yes",
            "_private": "no",
            "nested": {"secret": "no", "visible": "yes"},
        }
    ) == {"visible": "yes", "nested": {"visible": "yes"}}
