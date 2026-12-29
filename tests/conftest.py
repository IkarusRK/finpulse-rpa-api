from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from finpulse.api.main import create_app
from finpulse.api.repository import InMemoryIndicatorRepository
from finpulse.config import Settings
from finpulse.rpa.bcb_client import build_offline_snapshot


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    return Settings(
        app_env="test",
        api_keys="test_key_valid,test_key_admin",
        api_key_cache_ttl_seconds=30.0,
        rate_limit_capacity=50,
        rate_limit_refill_per_second=10.0,
        database_backend="memory",
        rpa_output_dir=tmp_path / "artifacts",
        rpa_enable_playwright_capture=False,
    )


@pytest.fixture()
def api_client(test_settings: Settings) -> TestClient:
    repo = InMemoryIndicatorRepository(initial_points=build_offline_snapshot())
    app = create_app(settings=test_settings, repository=repo)
    with TestClient(app) as client:
        yield client
