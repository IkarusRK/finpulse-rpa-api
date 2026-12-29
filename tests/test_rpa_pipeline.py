from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from openpyxl import load_workbook

from finpulse.config import Settings
from finpulse.rpa.bcb_client import CATALOG_BY_CODE, build_offline_snapshot, parse_bcb_payload
from finpulse.rpa.excel_reporter import generate_excel_report
from finpulse.rpa.notifier import build_discord_payload, build_slack_payload
from finpulse.rpa.quality_gates import run_quality_gates
from finpulse.rpa.runner import run_rpa_pipeline
from finpulse.schemas import IndicatorPoint


def test_parse_bcb_payload_converts_br_date_and_decimal() -> None:
    raw = [
        {"data": "10/12/2026", "valor": "5.7412"},
        {"data": "09/12/2026", "valor": "5,7100"},
    ]
    points = parse_bcb_payload(CATALOG_BY_CODE["USD_PTAX"], raw)
    assert len(points) == 2
    assert points[0].reference_date == date(2026, 12, 9)
    assert points[0].value == 5.71
    assert points[1].value == 5.7412


def test_quality_gates_pass_on_clean_snapshot() -> None:
    points = build_offline_snapshot()
    passed, checks = run_quality_gates(points)
    assert passed is True
    assert len(checks) == 12  # 4 series x 3 gates


def test_quality_gates_detect_out_of_bounds_and_anomaly_jump() -> None:
    points = build_offline_snapshot()
    # Injeta anomalia absurda no USD_PTAX
    points.append(
        IndicatorPoint(
            series_code="USD_PTAX",
            series_name="Dolar Americano (PTAX Venda)",
            bcb_series_id=1,
            reference_date=date(2099, 1, 1),
            value=99.5,
            unit="BRL",
        )
    )
    passed, checks = run_quality_gates(points)
    assert passed is False
    failed_names = {c.check_name for c in checks if not c.passed}
    assert "bounds_check" in failed_names
    assert "anomaly_jump" in failed_names


def test_generate_excel_report_and_webhook_payloads(tmp_path: Path) -> None:
    points = build_offline_snapshot()
    _, checks = run_quality_gates(points)
    xlsx_path = generate_excel_report(points, checks, output_dir=tmp_path)
    assert xlsx_path.exists()

    wb = load_workbook(xlsx_path)
    assert "Resumo_Executivo" in wb.sheetnames
    assert "Serie_Historica" in wb.sheetnames
    assert "Quality_Gates" in wb.sheetnames


@pytest.mark.asyncio
async def test_full_offline_rpa_pipeline_generates_report_and_html(tmp_path: Path) -> None:
    settings = Settings(rpa_output_dir=tmp_path / "artifacts", rpa_enable_playwright_capture=False)
    points, summary = await run_rpa_pipeline(
        settings,
        offline_only=True,
        capture_screenshot=False,
        send_notifications=False,
    )
    assert len(points) > 0
    assert summary.quality_passed is True
    assert summary.report_path is not None
    assert Path(summary.report_path).exists()

    discord_payload = build_discord_payload(summary)
    slack_payload = build_slack_payload(summary)
    assert discord_payload["embeds"][0]["title"].startswith("FinPulse RPA")
    assert summary.run_id in slack_payload["text"]
