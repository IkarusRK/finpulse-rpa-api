from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from finpulse.api.auth import ApiKeyAuthenticator
from finpulse.api.main import create_app
from finpulse.api.repository import InMemoryIndicatorRepository
from finpulse.config import Settings
from finpulse.rpa.bcb_client import build_offline_snapshot


def test_missing_or_invalid_api_key_returns_401(api_client: TestClient) -> None:
    no_key = api_client.get("/v1/rates/latest")
    assert no_key.status_code == 401

    bad_key = api_client.get("/v1/rates/latest", headers={"X-API-Key": "chave_errada"})
    assert bad_key.status_code == 401


def test_authenticator_ttl_cache_tracks_hashed_keys() -> None:
    auth = ApiKeyAuthenticator(valid_keys={"secret_1"}, cache_ttl_seconds=60.0)
    assert auth.verify("secret_1") is True
    assert auth.verify("wrong") is False
    assert auth.cache_size == 2


def test_token_bucket_rate_limit_blocks_burst_and_exposes_headers(tmp_path: Path) -> None:
    strict_settings = Settings(
        api_keys="burst_key",
        rate_limit_capacity=2,
        rate_limit_refill_per_second=0.1,
        database_backend="memory",
        rpa_output_dir=tmp_path / "artifacts",
    )
    app = create_app(
        settings=strict_settings,
        repository=InMemoryIndicatorRepository(initial_points=build_offline_snapshot()),
    )

    with TestClient(app) as client:
        headers = {"X-API-Key": "burst_key"}
        r1 = client.get("/v1/rates/latest", headers=headers)
        r2 = client.get("/v1/rates/latest", headers=headers)
        r3 = client.get("/v1/rates/latest", headers=headers)

        assert r1.status_code == 200
        assert r1.headers["X-RateLimit-Remaining"] == "1"
        assert r2.status_code == 200
        assert r2.headers["X-RateLimit-Remaining"] == "0"
        assert r3.status_code == 429
        assert "Retry-After" in r3.headers

        # /health e /metrics permanecem isentos do rate limiter
        assert client.get("/health").status_code == 200
        metrics_text = client.get("/metrics").text
        assert "finpulse_rate_limit_rejections_total 1.0" in metrics_text
