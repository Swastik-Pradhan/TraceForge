"""Lightweight demo access authentication and per-IP rate limiting for public deployments."""

from __future__ import annotations

import hmac
import math
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

from app.core.config import Settings, get_settings


class SlidingWindowRateLimiter:
    """Thread-safe in-memory per-IP sliding-window rate limiter (60-second window)."""

    def __init__(self, window_seconds: float = 60.0) -> None:
        self._window_seconds = window_seconds
        self._lock = threading.Lock()
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)

    def check(self, bucket: str, client_ip: str, limit: int) -> tuple[bool, int]:
        """Record a hit if below limit; return (allowed, retry_after_seconds)."""
        now = time.monotonic()
        cutoff = now - self._window_seconds
        key = (bucket, client_ip)
        with self._lock:
            dq = self._hits[key]
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= limit:
                oldest = dq[0]
                retry_after = max(1, int(math.ceil(oldest + self._window_seconds - now)))
                return False, retry_after
            dq.append(now)
            return True, 0

    def reset(self) -> None:
        """Clear all recorded rate-limit buckets (used by unit tests)."""
        with self._lock:
            self._hits.clear()


rate_limiter = SlidingWindowRateLimiter(window_seconds=60.0)


def extract_client_ip(request: Request, settings: Settings | None = None) -> str:
    """Resolve client IP safely, trusting X-Forwarded-For only when configured."""
    cfg = settings or get_settings()
    if cfg.trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for", "").strip()
        if forwarded:
            first_ip = forwarded.split(",")[0].strip()
            if first_ip:
                return first_ip
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def require_demo_auth(request: Request) -> None:
    """Enforce optional demo access token on mutating and LLM-powered endpoints.

    When neither DEMO_ACCESS_TOKEN nor DEMO_AUTH_REQUIRED is enabled, requests
    pass cleanly to preserve zero-friction local development.
    """
    cfg = get_settings()
    if not cfg.demo_auth_enabled:
        return

    expected = cfg.demo_access_token.strip()
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Demo authentication is enabled but DEMO_ACCESS_TOKEN is not configured.",
        )

    supplied = request.headers.get("x-demo-token", "").strip()
    if not supplied:
        auth_header = request.headers.get("authorization", "").strip()
        if auth_header.lower().startswith("bearer "):
            supplied = auth_header[7:].strip()

    if not supplied or not hmac.compare_digest(supplied.encode("utf-8"), expected.encode("utf-8")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Demo access token required or invalid. Supply X-Demo-Token.",
            headers={"WWW-Authenticate": "Bearer"},
        )


def _enforce_rate_limit(request: Request, bucket: str, limit: int, label: str) -> None:
    cfg = get_settings()
    if not cfg.rate_limit_enabled:
        return
    ip = extract_client_ip(request, cfg)
    allowed, retry_after = rate_limiter.check(bucket=bucket, client_ip=ip, limit=limit)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded for {label}. Retry after {retry_after}s.",
            headers={"Retry-After": str(retry_after)},
        )


def rate_limit_ingest(request: Request) -> None:
    cfg = get_settings()
    _enforce_rate_limit(request, "ingest", cfg.rate_limit_ingest_per_min, "repository ingestion")


def rate_limit_mutate(request: Request) -> None:
    cfg = get_settings()
    _enforce_rate_limit(request, "mutate", cfg.rate_limit_mutate_per_min, "repository updates")


def rate_limit_ai(request: Request) -> None:
    cfg = get_settings()
    _enforce_rate_limit(request, "ai", cfg.rate_limit_ai_per_min, "AI/impact analysis")
