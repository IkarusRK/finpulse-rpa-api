from __future__ import annotations

from io import BytesIO

from fastapi.testclient import TestClient
from openpyxl import load_workbook

AUTH_HEADERS = {"X-API-Key": "test_key_valid"}


def test_health_endpoint_is_public(api_client: TestClient) -> None:
    resp = api_client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["records_available"] > 0
    assert "X-Request-ID" in resp.headers
    assert "X-Process-Time-Ms" in resp.headers


def test_list_indicators_filtered_by_series(api_client: TestClient) -> None:
    resp = api_client.get("/v1/indicators?series_code=USD_PTAX&limit=5", headers=AUTH_HEADERS)
    assert resp.status_code == 200
    body = resp.json()
    assert body["series_code"] == "USD_PTAX"
    assert body["total"] == 5
    assert all(item["series_code"] == "USD_PTAX" for item in body["items"])


def test_latest_rates_returns_all_four_series(api_client: TestClient) -> None:
    resp = api_client.get("/v1/rates/latest", headers=AUTH_HEADERS)
    assert resp.status_code == 200
    body = resp.json()
    codes = {r["series_code"] for r in body["rates"]}
    assert codes == {"USD_PTAX", "EUR_PTAX", "SELIC", "IPCA"}
    usd = next(r for r in body["rates"] if r["series_code"] == "USD_PTAX")
    assert usd["previous_value"] is not None
    assert usd["variation_pct"] is not None


def test_trigger_rpa_offline_and_list_runs(api_client: TestClient) -> None:
    trigger = api_client.post("/v1/rpa/trigger?offline=true", headers=AUTH_HEADERS)
    assert trigger.status_code == 201
    summary = trigger.json()
    assert summary["status"] == "success"
    assert summary["quality_passed"] is True
    assert summary["records_collected"] > 0

    runs = api_client.get("/v1/rpa/runs", headers=AUTH_HEADERS)
    assert runs.status_code == 200
    assert len(runs.json()) == 1
    assert runs.json()[0]["run_id"] == summary["run_id"]


def test_export_excel_report_endpoint_returns_valid_xlsx(api_client: TestClient) -> None:
    resp = api_client.get("/v1/reports/export", headers=AUTH_HEADERS)
    assert resp.status_code == 200
    assert "spreadsheetml.sheet" in resp.headers["content-type"]

    wb = load_workbook(BytesIO(resp.content))
    assert wb.sheetnames == ["Resumo_Executivo", "Serie_Historica", "Quality_Gates"]
    assert wb["Resumo_Executivo"].max_row == 5  # header + 4 series


def test_prometheus_metrics_endpoint_exposes_counters(api_client: TestClient) -> None:
    api_client.get("/v1/rates/latest", headers=AUTH_HEADERS)
    resp = api_client.get("/metrics")
    assert resp.status_code == 200
    assert "finpulse_http_requests_total" in resp.text
    assert "finpulse_http_request_duration_seconds" in resp.text
