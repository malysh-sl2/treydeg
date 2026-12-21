"""Local API security: session-token auth + Origin checks (spec section 09).

The backend listens on loopback only. Every /api request must carry the
per-session token issued at startup. Browser origins are validated to prevent
other local pages from driving the app. No open CORS is configured.
"""

from __future__ import annotations

import hmac
from typing import Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

TOKEN_HEADER = "X-Session-Token"
# Endpoints reachable without a token (readiness probes only).
PUBLIC_PATHS = frozenset({"/api/health"})


class LocalSecurityMiddleware(BaseHTTPMiddleware):
    """Enforce session token and Origin validation for the local API."""

    def __init__(self, app, session_token: str, allowed_origins: tuple[str, ...]):
        super().__init__(app)
        self._session_token = session_token
        self._allowed_origins = allowed_origins

    async def dispatch(self, request: Request, call_next: Callable) -> JSONResponse:
        path = request.url.path
        if not path.startswith("/api"):
            return await call_next(request)

        origin = request.headers.get("origin")
        if origin is not None and origin not in self._allowed_origins:
            return JSONResponse(
                status_code=403,
                content={"detail": "Origin is not allowed", "code": "ORIGIN_FORBIDDEN"},
            )

        if path in PUBLIC_PATHS:
            return await call_next(request)

        provided = request.headers.get(TOKEN_HEADER, "")
        if not provided or not hmac.compare_digest(provided, self._session_token):
            return JSONResponse(
                status_code=401,
                content={"detail": "Missing or invalid session token", "code": "UNAUTHORIZED"},
            )
        return await call_next(request)
