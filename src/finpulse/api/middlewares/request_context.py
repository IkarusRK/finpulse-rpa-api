from __future__ import annotations

import logging
import time
from uuid import uuid4

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware

logger = logging.getLogger("finpulse.http")


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Anexa X-Request-ID, X-Process-Time-Ms, metricas Prometheus e log JSON estruturado."""

    async def dispatch(self, request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or uuid4().hex
        start = time.perf_counter()
        response = await call_next(request)
        elapsed_seconds = time.perf_counter() - start
        duration_ms = round(elapsed_seconds * 1000.0, 2)

        response.headers["X-Request-ID"] = request_id
        response.headers["X-Process-Time-Ms"] = f"{duration_ms:.2f}"

        metrics = getattr(request.app.state, "metrics", None)
        if metrics is not None:
            metrics.http_requests_total.labels(
                method=request.method,
                path=request.url.path,
                status_code=str(response.status_code),
            ).inc()
            metrics.http_request_duration_seconds.labels(
                method=request.method,
                path=request.url.path,
            ).observe(elapsed_seconds)

        logger.info(
            "http_request",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
                "client": request.client.host if request.client else "unknown",
            },
        )
        return response
