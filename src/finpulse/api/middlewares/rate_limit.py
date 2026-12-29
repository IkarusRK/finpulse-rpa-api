from __future__ import annotations

import threading
import time
from dataclasses import dataclass

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware


@dataclass
class _Bucket:
    tokens: float
    last_refill: float


class TokenBucketRateLimiter:
    """Implementacao thread-safe do algoritmo Token Bucket por identificador de cliente."""

    def __init__(self, capacity: int, refill_per_second: float) -> None:
        self.capacity = float(capacity)
        self.refill_per_second = float(refill_per_second)
        self._buckets: dict[str, _Bucket] = {}
        self._lock = threading.Lock()

    def allow(self, key: str) -> tuple[bool, int, float]:
        now = time.monotonic()
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                bucket = _Bucket(tokens=self.capacity, last_refill=now)
                self._buckets[key] = bucket
            else:
                elapsed = max(0.0, now - bucket.last_refill)
                bucket.tokens = min(self.capacity, bucket.tokens + elapsed * self.refill_per_second)
                bucket.last_refill = now

            if bucket.tokens >= 1.0:
                bucket.tokens -= 1.0
                return True, int(bucket.tokens), 0.0

            retry_after = (1.0 - bucket.tokens) / self.refill_per_second
            return False, 0, round(retry_after, 2)


class TokenBucketRateLimitMiddleware(BaseHTTPMiddleware):
    """Aplica Token Bucket Rate Limiting nas rotas /v1/* expondo headers padrao."""

    EXEMPT_PATHS = {"/health", "/metrics", "/docs", "/redoc", "/openapi.json"}

    def __init__(self, app, limiter: TokenBucketRateLimiter) -> None:
        super().__init__(app)
        self.limiter = limiter

    async def dispatch(self, request: Request, call_next):
        if request.url.path in self.EXEMPT_PATHS:
            return await call_next(request)

        client_key = request.headers.get("X-API-Key") or (
            request.client.host if request.client else "anonymous"
        )
        allowed, remaining, retry_after = self.limiter.allow(client_key)
        if not allowed:
            metrics = getattr(request.app.state, "metrics", None)
            if metrics is not None:
                metrics.rate_limit_rejections_total.inc()
            return JSONResponse(
                status_code=429,
                content={
                    "detail": "Limite de requisicoes excedido (Token Bucket). Tente novamente em instantes.",
                    "retry_after_seconds": retry_after,
                },
                headers={
                    "Retry-After": str(max(1, int(retry_after) + 1)),
                    "X-RateLimit-Remaining": "0",
                },
            )

        response = await call_next(request)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        return response
