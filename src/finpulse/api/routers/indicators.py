from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from finpulse.api.auth import require_api_key
from finpulse.api.repository import IndicatorRepository
from finpulse.rpa.runner import run_rpa_pipeline
from finpulse.schemas import IndicatorListResponse, LatestRatesResponse, RpaRunSummary

router = APIRouter(prefix="/v1", tags=["Indicadores Economicos"], dependencies=[Depends(require_api_key)])


@router.get("/indicators", response_model=IndicatorListResponse)
async def list_indicators(
    request: Request,
    series_code: Annotated[str | None, Query(description="Ex.: USD_PTAX, EUR_PTAX, SELIC, IPCA")] = None,
    start_date: Annotated[date | None, Query(description="Data inicial YYYY-MM-DD")] = None,
    end_date: Annotated[date | None, Query(description="Data final YYYY-MM-DD")] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
) -> IndicatorListResponse:
    repo: IndicatorRepository = request.app.state.repo
    items = await repo.list_indicators(
        series_code=series_code,
        start_date=start_date,
        end_date=end_date,
        limit=limit,
    )
    return IndicatorListResponse(
        total=len(items),
        series_code=series_code.upper() if series_code else None,
        items=items,
    )


@router.get("/rates/latest", response_model=LatestRatesResponse)
async def get_latest_rates(request: Request) -> LatestRatesResponse:
    repo: IndicatorRepository = request.app.state.repo
    rates = await repo.get_latest_rates()
    if not rates:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Nenhum indicador disponivel ainda. Dispare POST /v1/rpa/trigger.",
        )
    return LatestRatesResponse(rates=rates)


@router.post("/rpa/trigger", response_model=RpaRunSummary, status_code=status.HTTP_201_CREATED)
async def trigger_rpa_collection(
    request: Request,
    offline: Annotated[bool, Query(description="Usa snapshot deterministico sem chamada externa ao BCB")] = False,
) -> RpaRunSummary:
    settings = request.app.state.settings
    repo: IndicatorRepository = request.app.state.repo
    metrics = request.app.state.metrics

    points, summary = await run_rpa_pipeline(
        settings,
        offline_only=offline,
        capture_screenshot=False,
        send_notifications=False,
    )
    await repo.upsert_indicators(points)
    await repo.save_rpa_run(summary)
    metrics.rpa_runs_total.labels(status=summary.status).inc()
    return summary


@router.get("/rpa/runs", response_model=list[RpaRunSummary])
async def list_rpa_runs(
    request: Request,
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
) -> list[RpaRunSummary]:
    repo: IndicatorRepository = request.app.state.repo
    return await repo.list_rpa_runs(limit=limit)
