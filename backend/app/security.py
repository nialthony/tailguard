"""Security primitives: Solana Pubkey validation, error sanitization, rate limiting, HTTP headers."""

from __future__ import annotations

import hmac
import re
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request
from solders.pubkey import Pubkey
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

# Strip accidental secret tokens from any upstream error message
_SECRET_PATTERNS = [
    re.compile(r"CG-[A-Za-z0-9_-]{8,}"),
    re.compile(r"AIza[A-Za-z0-9_-]{16,}"),
    re.compile(r"x-cg-[a-z-]+-api-key['\"]?\s*[:=]\s*['\"]?[^\s'\"]+", re.IGNORECASE),
]


def validate_solana_pubkey(value: str, field_name: str = "address") -> str:
    """Strictly validates a Base58 32-byte Solana public key, preventing URL path traversal / SSRF."""
    cleaned = (value or "").strip()
    if not cleaned or "/" in cleaned or "\\" in cleaned or ".." in cleaned or "?" in cleaned:
        raise HTTPException(status_code=400, detail=f"Invalid Solana {field_name}: illegal characters.")
    try:
        pk = Pubkey.from_string(cleaned)
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid Solana {field_name}: must be a valid Base58 public key.",
        ) from exc
    return str(pk)


def sanitize_error_message(exc: Exception | str) -> str:
    text = str(exc)
    for pattern in _SECRET_PATTERNS:
        text = pattern.sub("[REDACTED]", text)
    return text[:260]


def verify_admin_token(provided_token: str | None, configured_token: str) -> None:
    """When POLICY_ADMIN_TOKEN is configured, require matching X-TailGuard-Admin-Token."""
    expected = (configured_token or "").strip()
    if not expected:
        return
    supplied = (provided_token or "").strip()
    if not supplied or not hmac.compare_digest(supplied, expected):
        raise HTTPException(
            status_code=403,
            detail="Admin token required (X-TailGuard-Admin-Token) to modify global policy.",
        )


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Applies defensive HTTP response headers across all API responses."""

    async def dispatch(self, request: Request, call_next) -> Response:  # type: ignore[override]
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
        # Keep Solana Actions / Blinks embeddable only on /actions.json & /api/actions/*
        if not request.url.path.startswith(("/actions.json", "/api/actions/")):
            response.headers.setdefault("X-Frame-Options", "DENY")
        return response


class SlidingWindowRateLimiter:
    """Lightweight per-IP sliding-window rate limiter protecting CoinGecko/Gemini/MCP quota."""

    def __init__(self, max_requests: int = 30, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, request: Request, bucket: str = "default") -> None:
        client_ip = (
            request.headers.get("x-forwarded-for", "").split(",")[0].strip()
            or (request.client.host if request.client else "unknown")
        )
        key = f"{bucket}:{client_ip}"
        now = time.monotonic()
        cutoff = now - self.window_seconds
        q = self._hits[key]
        while q and q[0] < cutoff:
            q.popleft()
        if len(q) >= self.max_requests:
            raise HTTPException(
                status_code=429,
                detail=f"Rate limit exceeded ({self.max_requests} req/{self.window_seconds}s). Retry shortly.",
            )
        q.append(now)

