import time

import pytest

from src.api.auth import (
    INTEGRATION_SESSION_HEADER,
    WEBHOOK_MANAGEMENT_SCOPE,
    IntegrationAuthService,
    Principal,
)
from src.api.webhooks import WebhookStore
from src.common.errors import AuthenticationError, AuthorizationError


class TestWebhookIntegrationAuth:
    def setup_method(self):
        self.auth_service = IntegrationAuthService()
        self.webhook_store = WebhookStore()
        self.workspace_id = "workspace-1"

    def register_principal(
        self,
        token,
        *,
        user_id="user-1",
        role="admin",
        scopes=None,
        disabled=False,
        anonymous=False,
        expires_at=None,
    ):
        principal = Principal(
            user_id=user_id,
            workspace_roles={self.workspace_id: role} if role else {},
            scopes=set(
                scopes if scopes is not None else {WEBHOOK_MANAGEMENT_SCOPE}
            ),
            disabled=disabled,
            anonymous=anonymous,
        )
        self.auth_service.register_token(
            token,
            principal,
            expires_at=expires_at,
        )

    def create_webhook(self, token):
        principal = self.auth_service.require_webhook_manager(
            f"Bearer {token}",
            self.workspace_id,
        )
        return self.webhook_store.create(
            self.workspace_id,
            "https://example.com/hook",
            "deploy hook",
            principal.user_id,
        )

    def create_webhook_from_headers(self, headers):
        principal = self.auth_service.require_webhook_manager_from_headers(
            headers,
            self.workspace_id,
        )
        return self.webhook_store.create(
            self.workspace_id,
            "https://example.com/hook",
            "deploy hook",
            principal.user_id,
        )

    def assert_denied_without_side_effect(self, exc_type, action):
        with pytest.raises(exc_type):
            action()
        assert self.webhook_store.list(self.workspace_id) == []

    def test_authorized_workspace_role_can_manage_webhooks(self):
        self.register_principal("valid-admin", user_id="admin-1")

        webhook = self.create_webhook("valid-admin")

        assert webhook["created_by"] == "admin-1"
        assert len(self.webhook_store.list(self.workspace_id)) == 1

    def test_authorized_browser_session_can_manage_webhooks(self):
        self.register_principal("valid-session", user_id="browser-user")

        webhook = self.create_webhook_from_headers(
            {INTEGRATION_SESSION_HEADER: "valid-session"}
        )

        assert webhook["created_by"] == "browser-user"
        assert len(self.webhook_store.list(self.workspace_id)) == 1

    def test_anonymous_request_is_denied_before_webhook_creation(self):
        self.assert_denied_without_side_effect(
            AuthenticationError,
            lambda: self.auth_service.require_webhook_manager_from_headers(
                {},
                self.workspace_id,
            ),
        )

    def test_unknown_stale_token_is_denied_before_webhook_creation(self):
        self.assert_denied_without_side_effect(
            AuthenticationError,
            lambda: self.create_webhook("stale-token"),
        )

    def test_revoked_token_is_denied_before_webhook_creation(self):
        self.register_principal("revoked-token")
        self.auth_service.revoke_token("revoked-token")

        self.assert_denied_without_side_effect(
            AuthenticationError,
            lambda: self.create_webhook("revoked-token"),
        )

    def test_expired_token_is_denied_before_webhook_creation(self):
        self.register_principal("expired-token", expires_at=time.time() - 1)

        self.assert_denied_without_side_effect(
            AuthenticationError,
            lambda: self.create_webhook("expired-token"),
        )

    def test_disabled_user_is_denied_before_webhook_creation(self):
        self.register_principal("disabled-token", disabled=True)

        self.assert_denied_without_side_effect(
            AuthorizationError,
            lambda: self.create_webhook("disabled-token"),
        )

    def test_disabled_browser_session_is_denied_before_creation(self):
        self.register_principal("disabled-session", disabled=True)

        self.assert_denied_without_side_effect(
            AuthorizationError,
            lambda: self.create_webhook_from_headers(
                {INTEGRATION_SESSION_HEADER: "disabled-session"}
            ),
        )

    def test_anonymous_principal_is_denied_before_webhook_creation(self):
        self.register_principal("anonymous-token", anonymous=True)

        self.assert_denied_without_side_effect(
            AuthenticationError,
            lambda: self.create_webhook("anonymous-token"),
        )

    def test_insufficient_scope_is_denied_before_webhook_creation(self):
        self.register_principal("wrong-scope", scopes={"agents:read"})

        self.assert_denied_without_side_effect(
            AuthorizationError,
            lambda: self.create_webhook("wrong-scope"),
        )

    def test_insufficient_workspace_role_is_denied_before_creation(self):
        self.register_principal("viewer-token", role="viewer")

        self.assert_denied_without_side_effect(
            AuthorizationError,
            lambda: self.create_webhook("viewer-token"),
        )
