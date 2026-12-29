from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Response

from finpulse import __version__
from finpulse.api.auth import ApiKeyAuthenticator
from finpulse.api.metrics import MetricsRegistry
from finpulse.api.middlewares import (
    RequestContextMiddleware,
    TokenBucketRateLimiter,
    TokenBucketRateLimitMiddleware,
)
from finpulse.api.repository import (
    AsyncpgIndicatorRepository,
    IndicatorRepository,
    InMemoryIndicatorRepository,
)
from finpulse.api.routers import indicators_router, reports_router
from finpulse.config import Settings
from finpulse.logging_config import configure_logging
from finpulse.rpa.bcb_client import build_offline_snapshot
from finpulse.schemas import HealthResponse


def create_app(
    settings: Settings | None = None,
    repository: IndicatorRepository | None = None,
) -> FastAPI:
    cfg = settings or Settings()
    configure_logging(cfg.log_level)

    if repository is not None:
        repo: IndicatorRepository = repository
    elif cfg.database_backend == "postgres":
        repo = AsyncpgIndicatorRepository(cfg.database_url)
    else:
        repo = InMemoryIndicatorRepository(initial_points=build_offline_snapshot())

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await repo.connect()
        if cfg.database_backend == "postgres":
            existing = await repo.count_records()
            if existing == 0:
                await repo.upsert_indicators(build_offline_snapshot())
        try:
            yield
        finally:
            await repo.close()

    app = FastAPI(
        title="FinPulse RPA & Economic Indicators API",
        description=(
            "API FastAPI assincrona + pipeline RPA para indicadores economicos publicos "
            "do Banco Central do Brasil (USD PTAX, EUR PTAX, Selic e IPCA)."
        ),
        version=__version__,
        lifespan=lifespan,
    )

    app.state.settings = cfg
    app.state.repo = repo
    app.state.metrics = MetricsRegistry()
    app.state.authenticator = ApiKeyAuthenticator(
        valid_keys=cfg.valid_api_keys,
        cache_ttl_seconds=cfg.api_key_cache_ttl_seconds,
    )

    limiter = TokenBucketRateLimiter(
        capacity=cfg.rate_limit_capacity,
        refill_per_second=cfg.rate_limit_refill_per_second,
    )
    app.add_middleware(TokenBucketRateLimitMiddleware, limiter=limiter)
    app.add_middleware(RequestContextMiddleware)

    @app.get("/health", response_model=HealthResponse, tags=["Observabilidade"])
    async def health() -> HealthResponse:
        total = await repo.count_records()
        return HealthResponse(
            status="ok",
            version=__version__,
            database_backend=cfg.database_backend,
            records_available=total,
        )

    @app.get("/metrics", tags=["Observabilidade"])
    async def metrics_endpoint() -> Response:
        payload, content_type = app.state.metrics.render_prometheus()
        return Response(content=payload, media_type=content_type)

    app.include_router(indicators_router)
    app.include_router(reports_router)
    return app


app = create_app()
