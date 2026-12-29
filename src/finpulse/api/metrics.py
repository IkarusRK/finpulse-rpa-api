from __future__ import annotations

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Histogram,
    generate_latest,
)


class MetricsRegistry:
    # usa registry isolado por instancia pra nao colidir em testes com varios create_app()
    def __init__(self) -> None:
        self.registry = CollectorRegistry()
        self.http_requests_total = Counter(
            "finpulse_http_requests_total",
            "Total de requisicoes HTTP processadas.",
            labelnames=("method", "path", "status_code"),
            registry=self.registry,
        )
        self.http_request_duration_seconds = Histogram(
            "finpulse_http_request_duration_seconds",
            "Latencia HTTP em segundos.",
            labelnames=("method", "path"),
            buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5),
            registry=self.registry,
        )
        self.rate_limit_rejections_total = Counter(
            "finpulse_rate_limit_rejections_total",
            "Total de requisicoes bloqueadas pelo rate limit.",
            registry=self.registry,
        )
        self.rpa_runs_total = Counter(
            "finpulse_rpa_runs_total",
            "Execucoes do pipeline RPA por status.",
            labelnames=("status",),
            registry=self.registry,
        )

    def render_prometheus(self) -> tuple[bytes, str]:
        return generate_latest(self.registry), CONTENT_TYPE_LATEST
