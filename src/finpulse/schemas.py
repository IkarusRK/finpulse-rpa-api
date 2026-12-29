from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Literal

from pydantic import BaseModel, Field


class IndicatorPoint(BaseModel):
    """Ponto individual de uma serie economica publica do Banco Central (SGS)."""

    series_code: str = Field(description="Identificador curto (USD_PTAX, EUR_PTAX, SELIC, IPCA)")
    series_name: str
    bcb_series_id: int
    reference_date: date
    value: float
    unit: str
    source: str = "BCB-SGS"
    collected_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class QualityCheckResult(BaseModel):
    """Resultado de um quality gate automatizado aplicado sobre os dados coletados."""

    check_name: str
    series_code: str
    passed: bool
    detail: str


class RpaRunSummary(BaseModel):
    """Resumo auditavel de uma execucao do robo RPA."""

    run_id: str
    status: Literal["success", "warning", "failed"]
    source_mode: Literal["live_bcb", "offline_snapshot"]
    records_collected: int
    quality_passed: bool
    quality_checks: list[QualityCheckResult] = Field(default_factory=list)
    report_path: str | None = None
    screenshot_path: str | None = None
    started_at: datetime
    finished_at: datetime


class IndicatorListResponse(BaseModel):
    total: int
    series_code: str | None = None
    items: list[IndicatorPoint]


class LatestRateItem(BaseModel):
    series_code: str
    series_name: str
    reference_date: date
    value: float
    previous_value: float | None = None
    variation_pct: float | None = None
    unit: str


class LatestRatesResponse(BaseModel):
    generated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    rates: list[LatestRateItem]


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    service: str = "finpulse-rpa-api"
    version: str
    database_backend: str
    records_available: int
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
