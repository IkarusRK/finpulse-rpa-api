from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta

import httpx

from finpulse.schemas import IndicatorPoint

logger = logging.getLogger("finpulse.rpa.bcb")


@dataclass(frozen=True)
class SeriesSpec:
    code: str
    name: str
    bcb_series_id: int
    unit: str
    min_bound: float
    max_bound: float
    max_step_change: float
    jump_mode: str = "relative_pct"  # "relative_pct" para moedas, "abs_diff" para taxas (% a.m./a.a.)


SERIES_CATALOG: tuple[SeriesSpec, ...] = (
    SeriesSpec(
        code="USD_PTAX",
        name="Dolar Americano (PTAX Venda)",
        bcb_series_id=1,
        unit="BRL",
        min_bound=2.0,
        max_bound=12.0,
        max_step_change=15.0,
        jump_mode="relative_pct",
    ),
    SeriesSpec(
        code="EUR_PTAX",
        name="Euro (PTAX Venda)",
        bcb_series_id=21619,
        unit="BRL",
        min_bound=2.5,
        max_bound=14.0,
        max_step_change=15.0,
        jump_mode="relative_pct",
    ),
    SeriesSpec(
        code="SELIC",
        name="Taxa Meta Selic (COPOM)",
        bcb_series_id=432,
        unit="% a.a.",
        min_bound=0.5,
        max_bound=30.0,
        max_step_change=3.0,
        jump_mode="abs_diff",
    ),
    SeriesSpec(
        code="IPCA",
        name="IPCA (Variacao Mensal)",
        bcb_series_id=433,
        unit="% a.m.",
        min_bound=-2.0,
        max_bound=5.0,
        max_step_change=2.5,
        jump_mode="abs_diff",
    ),
)

CATALOG_BY_CODE: dict[str, SeriesSpec] = {spec.code: spec for spec in SERIES_CATALOG}


def parse_bcb_payload(spec: SeriesSpec, payload: list[dict[str, str]]) -> list[IndicatorPoint]:
    points: list[IndicatorPoint] = []
    for item in payload:
        raw_date = str(item.get("data", "")).strip()
        raw_value = str(item.get("valor", "")).strip().replace(",", ".")
        if not raw_date or not raw_value:
            continue
        parsed_date = datetime.strptime(raw_date, "%d/%m/%Y").date()
        points.append(
            IndicatorPoint(
                series_code=spec.code,
                series_name=spec.name,
                bcb_series_id=spec.bcb_series_id,
                reference_date=parsed_date,
                value=round(float(raw_value), 4),
                unit=spec.unit,
                source="BCB-SGS",
            )
        )
    points.sort(key=lambda p: p.reference_date)
    return points


def build_offline_snapshot(reference_day: date | None = None) -> list[IndicatorPoint]:
    anchor = reference_day or date.today()
    daily_dates = [anchor - timedelta(days=offset) for offset in range(6, -1, -1)]
    monthly_dates = [anchor - timedelta(days=30 * offset) for offset in range(5, -1, -1)]

    series_values: dict[str, tuple[list[date], list[float]]] = {
        "USD_PTAX": (daily_dates, [5.68, 5.71, 5.74, 5.70, 5.73, 5.76, 5.75]),
        "EUR_PTAX": (daily_dates, [6.15, 6.18, 6.20, 6.17, 6.21, 6.24, 6.22]),
        "SELIC": (daily_dates, [13.25, 13.25, 13.25, 13.25, 13.25, 13.25, 13.25]),
        "IPCA": (monthly_dates, [0.38, 0.44, 0.56, 0.39, 0.52, 0.41]),
    }

    points: list[IndicatorPoint] = []
    for spec in SERIES_CATALOG:
        dates, values = series_values[spec.code]
        for ref_date, val in zip(dates, values, strict=True):
            points.append(
                IndicatorPoint(
                    series_code=spec.code,
                    series_name=spec.name,
                    bcb_series_id=spec.bcb_series_id,
                    reference_date=ref_date,
                    value=val,
                    unit=spec.unit,
                    source="BCB-SGS-Snapshot",
                )
            )
    return points


class BcbSgsClient:
    BASE_URL = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{series_id}/dados"
    DEFAULT_HEADERS = {
        "Accept": "application/json",
        "User-Agent": "finpulse-rpa/1.0",
        "Cache-Control": "no-cache",
    }

    def __init__(self, timeout_seconds: float = 15.0) -> None:
        self.timeout_seconds = timeout_seconds

    async def fetch_series(self, spec: SeriesSpec, limit: int = 10) -> list[IndicatorPoint]:
        base = self.BASE_URL.format(series_id=spec.bcb_series_id)
        async with httpx.AsyncClient(
            timeout=self.timeout_seconds,
            headers=self.DEFAULT_HEADERS,
            follow_redirects=True,
        ) as client:
            resp = await client.get(f"{base}/ultimos/{limit}", params={"formato": "json"})

            # A CDN do BCB as vezes devolve 304 vazio em /ultimos (ex.: serie 21619).
            # Quando acontece, fazemos fallback para busca por janela de datas.
            if resp.status_code != 200:
                end = date.today()
                lookback_days = 365 if spec.code == "IPCA" else 90
                start = end - timedelta(days=lookback_days)
                resp = await client.get(
                    base,
                    params={
                        "formato": "json",
                        "dataInicial": start.strftime("%d/%m/%Y"),
                        "dataFinal": end.strftime("%d/%m/%Y"),
                    },
                )

            resp.raise_for_status()
            payload = resp.json()

        if not isinstance(payload, list):
            raise ValueError(f"Resposta inesperada do BCB para {spec.code}.")
        points = parse_bcb_payload(spec, payload)
        return points[-limit:]

    async def collect_all(
        self,
        limit: int = 10,
        allow_offline_fallback: bool = True,
    ) -> tuple[list[IndicatorPoint], str]:
        collected: list[IndicatorPoint] = []
        try:
            for spec in SERIES_CATALOG:
                points = await self.fetch_series(spec, limit=limit)
                collected.extend(points)
            if collected:
                return collected, "live_bcb"
        except Exception as exc:
            logger.warning("Erro ao consultar BCB (%s).", exc)
            if not allow_offline_fallback:
                raise

        return build_offline_snapshot(), "offline_snapshot"
