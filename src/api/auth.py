"""Authentication helpers shared by API middleware."""

from __future__ import annotations

import base64
import json
import os
import time
from dataclasses import dataclass, field
from typing import Iterable, Mapping, Optional


DOCS_READ_SCOPE = "docs:read"
WORKSPACE_READER_ROLE = "workspace:reader"


class AuthError(Exception):
    """Raised when a bearer token cannot satisfy an auth requirement."""


@dataclass(frozen=True)
class Principal:
    subject: str
    scopes: frozenset[str] = field(default_factory=frozenset)
    workspace_roles: frozenset[str] = field(default_factory=frozenset)


def authenticate_bearer(
    authorization: str,
    *,
    required_scopes: Iterable[str] = (),
    required_workspace_roles: Iterable[str] = (),
) -> Principal:
    raw_token = _extract_bearer_token(authorization)
    if raw_token in _revoked_tokens():
        raise AuthError("revoked token")

    claims = _decode_claims(raw_token)
    if claims is None:
        principal = _legacy_principal(raw_token)
    else:
        principal = _principal_from_claims(claims)

    missing_scopes = set(required_scopes) - set(principal.scopes)
    if missing_scopes:
        raise AuthError("insufficient token scope")

    missing_roles = (
        set(required_workspace_roles) - set(principal.workspace_roles)
    )
    if missing_roles:
        raise AuthError("insufficient workspace role")

    return principal


def make_claims_token(claims: Mapping[str, object]) -> str:
    payload = json.dumps(dict(claims), separators=(",", ":")).encode("utf-8")
    encoded = base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")
    return f"claims.{encoded}"


def _extract_bearer_token(authorization: str) -> str:
    if not authorization.startswith("Bearer "):
        raise AuthError("missing bearer token")
    raw_token = authorization.removeprefix("Bearer ").strip()
    if not raw_token:
        raise AuthError("blank bearer token")
    return raw_token


def _decode_claims(raw_token: str) -> Optional[Mapping[str, object]]:
    if not raw_token.startswith("claims."):
        return None
    encoded = raw_token.removeprefix("claims.")
    try:
        padded = encoded + "=" * (-len(encoded) % 4)
        decoded = base64.urlsafe_b64decode(padded.encode("ascii"))
        claims = json.loads(decoded.decode("utf-8"))
    except (ValueError, json.JSONDecodeError) as exc:
        raise AuthError("malformed bearer token") from exc
    if not isinstance(claims, Mapping):
        raise AuthError("malformed bearer claims")
    return claims


def _principal_from_claims(claims: Mapping[str, object]) -> Principal:
    if claims.get("revoked"):
        raise AuthError("revoked token")

    expires_at = claims.get("exp")
    if expires_at is not None and float(expires_at) <= time.time():
        raise AuthError("stale bearer token")

    subject = claims.get("sub")
    if not isinstance(subject, str) or not subject:
        raise AuthError("missing token subject")

    return Principal(
        subject=subject,
        scopes=frozenset(_claim_values(claims.get("scopes"))),
        workspace_roles=frozenset(
            _claim_values(claims.get("workspace_roles"))
        ),
    )


def _legacy_principal(raw_token: str) -> Principal:
    return Principal(
        subject=raw_token,
        scopes=frozenset(("api:read", "api:write", DOCS_READ_SCOPE)),
        workspace_roles=frozenset((WORKSPACE_READER_ROLE,)),
    )


def _claim_values(value: object) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [part for part in value.split() if part]
    if isinstance(value, Iterable):
        return [str(part) for part in value if str(part)]
    raise AuthError("malformed token claim")


def _revoked_tokens() -> set[str]:
    configured = os.getenv("API_REVOKED_TOKENS", "")
    return {token.strip() for token in configured.split(",") if token.strip()}
