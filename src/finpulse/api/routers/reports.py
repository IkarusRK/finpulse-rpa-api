from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response

from finpulse.api.auth import require_api_key
from finpulse.api.repository import IndicatorRepository
from finpulse.rpa.excel_reporter import generate_excel_bytes
from finpulse.rpa.quality_gates import run_quality_gates

router = APIRouter(prefix="/v1/reports", tags=["Relatorios"], dependencies=[Depends(require_api_key)])


@router.get("/export")
async def export_excel_report(
    request: Request,
    series_code: Annotated[str | None, Query(description="Filtra por uma serie especifica")] = None,
) -> Response:
    repo: IndicatorRepository = request.app.state.repo
    points = await repo.list_indicators(series_code=series_code, limit=500)
    _, quality_checks = run_quality_gates(points)
    workbook_bytes = generate_excel_bytes(points, quality_checks)

    stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    filename = f"finpulse_report_{stamp}.xlsx"
    return Response(
        content=workbook_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
