from __future__ import annotations

import os

from locust import HttpUser, between, task


class FinPulseApiUser(HttpUser):
    """Teste de carga Locust simulando clientes consultando a API FinPulse."""

    wait_time = between(0.2, 1.0)

    def on_start(self) -> None:
        api_key = os.getenv("FINPULSE_API_KEY", "finpulse_demo_key_readonly")
        self.headers = {"X-API-Key": api_key}

    @task(5)
    def latest_rates(self) -> None:
        self.client.get("/v1/rates/latest", headers=self.headers, name="/v1/rates/latest")

    @task(3)
    def list_usd_indicators(self) -> None:
        self.client.get(
            "/v1/indicators?series_code=USD_PTAX&limit=10",
            headers=self.headers,
            name="/v1/indicators?series_code=USD_PTAX",
        )

    @task(1)
    def health_check(self) -> None:
        self.client.get("/health", name="/health")
