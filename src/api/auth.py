"""Integration authentication and permission checks."""

import time
from dataclasses import dataclass, field
from typing import Dict, Mapping, Optional, Set

from src.common.errors import AuthenticationError, AuthorizationError


WEBHOOK_MANAGEMENT_SCOPE = "webhooks:manage"
WEBHOOK_MANAGER_ROLES = {"owner", "admin", "webhook_manager"}
INTEGRATION_SESSION_HEADER = "x-integration-session"


def has_integration_credentials(headers: Mapping[str, str]) -> bool:
    authorization = headers.get("Authorization", "")
    if authorization.startswith("Bearer "):
        return True
    return bool(headers.get(INTEGRATION_SESSION_HEADER, "").strip())


@dataclass(frozen=True)
class Principal:
    user_id: str
    workspace_roles: Dict[str, str] = field(default_factory=dict)
    scopes: Set[str] = field(default_factory=set)
    disabled: bool = False
    anonymous: bool = False


@dataclass
class TokenRecord:
    principal: Principal
    expires_at: Optional[float] = None
    revoked: bool = False


class IntegrationAuthService:
    """Central authorization service for integration-auth protected actions."""

    def __init__(self):
        self._tokens: Dict[str, TokenRecord] = {}

    def register_token(
        self,
        token: str,
        principal: Principal,
        expires_at: Optional[float] = None,
    ) -> None:
        if not token:
            raise ValueError("token must not be empty")
        self._tokens[token] = TokenRecord(
            principal=principal,
            expires_at=expires_at,
        )

    def revoke_token(self, token: str) -> None:
        record = self._tokens.get(token)
        if record:
            record.revoked = True

    def clear(self) -> None:
        self._tokens.clear()

    def authenticate_bearer(self, authorization: str) -> Principal:
        if not authorization.startswith("Bearer "):
            raise AuthenticationError("Missing bearer token")

        token = authorization.removeprefix("Bearer ").strip()
        return self._authenticate_token(token, token_label="bearer token")

    def authenticate_session(self, session_token: str) -> Principal:
        if not session_token:
            raise AuthenticationError("Missing integration session")
        return self._authenticate_token(
            session_token.strip(),
            token_label="integration session",
        )

    def require_webhook_manager(
        self,
        authorization: str,
        workspace_id: str,
    ) -> Principal:
        principal = self.authenticate_bearer(authorization)
        self._require_webhook_permissions(principal, workspace_id)
        return principal

    def require_webhook_manager_from_headers(
        self,
        headers: Mapping[str, str],
        workspace_id: str,
    ) -> Principal:
        authorization = headers.get("Authorization", "")
        if authorization.startswith("Bearer "):
            return self.require_webhook_manager(authorization, workspace_id)

        session_token = headers.get(INTEGRATION_SESSION_HEADER, "")
        principal = self.authenticate_session(session_token)
        self._require_webhook_permissions(principal, workspace_id)
        return principal

    def _authenticate_token(self, token: str, token_label: str) -> Principal:
        if not token:
            raise AuthenticationError(f"Missing {token_label}")

        record = self._tokens.get(token)
        if record is None:
            raise AuthenticationError(f"Unknown or stale {token_label}")
        if record.revoked:
            raise AuthenticationError(f"{token_label} has been revoked")
        if record.expires_at is not None and record.expires_at <= time.time():
            self._tokens.pop(token, None)
            raise AuthenticationError(f"{token_label} has expired")

        principal = record.principal
        if principal.anonymous:
            raise AuthenticationError(
                "Anonymous principals cannot manage webhooks"
            )
        if principal.disabled:
            raise AuthorizationError("Disabled users cannot manage webhooks")
        return principal

    def _require_webhook_permissions(
        self,
        principal: Principal,
        workspace_id: str,
    ) -> None:
        if WEBHOOK_MANAGEMENT_SCOPE not in principal.scopes:
            raise AuthorizationError("Missing webhook management scope")

        role = principal.workspace_roles.get(workspace_id)
        if role not in WEBHOOK_MANAGER_ROLES:
            raise AuthorizationError("Missing webhook manager workspace role")
