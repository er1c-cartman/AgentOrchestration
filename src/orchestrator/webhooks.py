"""Webhook registration and delivery guards."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Optional
from urllib.parse import urlparse
from uuid import uuid4


INTERNAL_PAYLOAD_KEYS = {
    "authorization",
    "debug_context",
    "internal_notes",
    "internal_retry_state",
    "run_metadata",
    "scheduler_state",
    "secret",
    "signing_secret",
    "token",
}


class WebhookValidationError(ValueError):
    """Raised when a webhook endpoint cannot be trusted."""


@dataclass(frozen=True)
class WebhookEndpoint:
    endpoint_id: str
    workspace_id: str
    url: str
    enabled: bool = True
    secret_version: int = 1


@dataclass(frozen=True)
class WebhookDeliveryRecord:
    delivery_id: str
    endpoint_id: str
    workspace_id: str
    event_type: str
    status: str
    public_payload: Dict[str, Any] = field(default_factory=dict)
    reason: Optional[str] = None
    attempts: int = 1


def _is_internal_key(key: str) -> bool:
    normalized = key.lower()
    return normalized.startswith("_") or normalized in INTERNAL_PAYLOAD_KEYS


def shape_public_payload(value: Any) -> Any:
    """Return a webhook-safe copy with internal-only fields removed."""

    if isinstance(value, dict):
        return {
            key: shape_public_payload(item)
            for key, item in value.items()
            if not _is_internal_key(str(key))
        }
    if isinstance(value, list):
        return [shape_public_payload(item) for item in value]
    return value


class WebhookRegistry:
    def __init__(self, *, environment: str = "production"):
        self.environment = environment
        self._endpoints: Dict[str, WebhookEndpoint] = {}

    @property
    def endpoints(self) -> Dict[str, WebhookEndpoint]:
        return dict(self._endpoints)

    def register_endpoint(
        self,
        *,
        workspace_id: str,
        url: str,
        enabled: bool = True,
        secret_version: int = 1,
    ) -> WebhookEndpoint:
        self._validate_endpoint_url(url)
        endpoint = WebhookEndpoint(
            endpoint_id=str(uuid4()),
            workspace_id=workspace_id,
            url=url,
            enabled=enabled,
            secret_version=secret_version,
        )
        self._endpoints[endpoint.endpoint_id] = endpoint
        return endpoint

    def set_enabled(self, endpoint_id: str, enabled: bool) -> WebhookEndpoint:
        endpoint = self.require_endpoint(endpoint_id)
        updated = WebhookEndpoint(
            endpoint_id=endpoint.endpoint_id,
            workspace_id=endpoint.workspace_id,
            url=endpoint.url,
            enabled=enabled,
            secret_version=endpoint.secret_version,
        )
        self._endpoints[endpoint_id] = updated
        return updated

    def rotate_secret(self, endpoint_id: str) -> WebhookEndpoint:
        endpoint = self.require_endpoint(endpoint_id)
        updated = WebhookEndpoint(
            endpoint_id=endpoint.endpoint_id,
            workspace_id=endpoint.workspace_id,
            url=endpoint.url,
            enabled=endpoint.enabled,
            secret_version=endpoint.secret_version + 1,
        )
        self._endpoints[endpoint_id] = updated
        return updated

    def require_endpoint(self, endpoint_id: str) -> WebhookEndpoint:
        endpoint = self._endpoints.get(endpoint_id)
        if endpoint is None:
            raise WebhookValidationError("webhook endpoint does not exist")
        return endpoint

    def _validate_endpoint_url(self, url: str) -> None:
        parsed = urlparse(url)
        if not parsed.scheme or not parsed.netloc:
            raise WebhookValidationError(
                "webhook endpoint must be an absolute URL"
            )
        if parsed.username or parsed.password:
            raise WebhookValidationError(
                "webhook endpoint must not contain credentials"
            )
        if (
            self.environment == "production"
            and parsed.scheme.lower() != "https"
        ):
            raise WebhookValidationError(
                "production webhook endpoints must use HTTPS"
            )


class WebhookDeliveryService:
    def __init__(self, registry: WebhookRegistry):
        self.registry = registry
        self._records_by_key: Dict[str, WebhookDeliveryRecord] = {}

    def deliver(
        self,
        *,
        endpoint_id: str,
        workspace_id: str,
        event_type: str,
        payload: Dict[str, Any],
        idempotency_key: str,
        callback: Optional[Callable[[Dict[str, Any]], None]] = None,
        expected_secret_version: Optional[int] = None,
    ) -> WebhookDeliveryRecord:
        if idempotency_key in self._records_by_key:
            return self._records_by_key[idempotency_key]

        endpoint = self.registry.require_endpoint(endpoint_id)
        rejection = self._delivery_rejection(
            endpoint,
            workspace_id,
            expected_secret_version,
        )
        if rejection is not None:
            record = WebhookDeliveryRecord(
                delivery_id=idempotency_key,
                endpoint_id=endpoint_id,
                workspace_id=workspace_id,
                event_type=event_type,
                status="rejected",
                reason=rejection,
            )
            self._records_by_key[idempotency_key] = record
            return record

        public_payload = {
            "event": event_type,
            "workspace_id": workspace_id,
            "data": shape_public_payload(payload),
        }
        if callback is not None:
            callback(public_payload)

        record = WebhookDeliveryRecord(
            delivery_id=idempotency_key,
            endpoint_id=endpoint_id,
            workspace_id=workspace_id,
            event_type=event_type,
            status="delivered",
            public_payload=public_payload,
        )
        self._records_by_key[idempotency_key] = record
        return record

    @staticmethod
    def _delivery_rejection(
        endpoint: WebhookEndpoint,
        workspace_id: str,
        expected_secret_version: Optional[int],
    ) -> Optional[str]:
        if endpoint.workspace_id != workspace_id:
            return "workspace_mismatch"
        if not endpoint.enabled:
            return "endpoint_disabled"
        if (
            expected_secret_version is not None
            and expected_secret_version != endpoint.secret_version
        ):
            return "endpoint_secret_rotated"
        return None
