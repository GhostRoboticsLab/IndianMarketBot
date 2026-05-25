"""Optional bearer-token auth.

Activated by setting `IMBOT_AUTH_TOKEN`. If unset, all endpoints are open
(fine for localhost / LAN behind Tailscale; not for the public internet).
"""

from __future__ import annotations

import os
import secrets

from fastapi import HTTPException, Request, status


def _expected_token() -> str | None:
    return os.environ.get("IMBOT_AUTH_TOKEN") or None


def require_auth(request: Request) -> None:
    """FastAPI dependency. Raises 401 when token is set + header missing/wrong."""
    expected = _expected_token()
    if not expected:
        return                                                 # auth disabled

    header = request.headers.get("authorization", "")
    if not header.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    presented = header.removeprefix("Bearer ").strip()
    if not secrets.compare_digest(presented, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Bad token",
        )


def require_auth_ws_token(token: str | None) -> bool:
    """WebSocket variant — the client passes ?token=... as a query param.

    Returns True if auth passes (or is disabled), False otherwise.
    """
    expected = _expected_token()
    if not expected:
        return True
    if token is None:
        return False
    return secrets.compare_digest(token, expected)
