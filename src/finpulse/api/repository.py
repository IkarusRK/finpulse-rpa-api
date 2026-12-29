from __future__ import annotations

from abc import ABC, abstractmethod
from collections import defaultdict
from datetime import date

import asyncpg

from finpulse.schemas import IndicatorPoint, LatestRateItem, RpaRunSummary


class IndicatorRepository(ABC):
    """Contrato assincrono de persistencia para indicadores economicos e historico RPA."""

    @abstractmethod
    async def connect(self) -> None: ...

    @abstractmethod
    async def close(self) -> None: ...

    @abstractmethod
    async def upsert_indicators(self, points: list[IndicatorPoint]) -> int: ...

    @abstractmethod
    async def list_indicators(
        self,
        series_code: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
        limit: int = 100,
    ) -> list[IndicatorPoint]: ...

    @abstractmethod
    async def get_latest_rates(self) -> list[LatestRateItem]: ...

    @abstractmethod
    async def count_records(self) -> int: ...

    @abstractmethod
    async def save_rpa_run(self, summary: RpaRunSummary) -> None: ...

    @abstractmethod
    async def list_rpa_runs(self, limit: int = 10) -> list[RpaRunSummary]: ...


class InMemoryIndicatorRepository(IndicatorRepository):
    """Repositorio em memoria para testes automatizados e execucao local sem Postgres."""

    def __init__(self, initial_points: list[IndicatorPoint] | None = None) -> None:
        self._points: dict[tuple[str, date], IndicatorPoint] = {}
        self._runs: list[RpaRunSummary] = []
        if initial_points:
            for pt in initial_points:
                self._points[(pt.series_code.upper(), pt.reference_date)] = pt

    async def connect(self) -> None:
        return None

    async def close(self) -> None:
        return None

    async def upsert_indicators(self, points: list[IndicatorPoint]) -> int:
        for pt in points:
            self._points[(pt.series_code.upper(), pt.reference_date)] = pt
        return len(points)

    async def list_indicators(
        self,
        series_code: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
        limit: int = 100,
    ) -> list[IndicatorPoint]:
        items = list(self._points.values())
        if series_code:
            code_up = series_code.strip().upper()
            items = [p for p in items if p.series_code.upper() == code_up]
        if start_date:
            items = [p for p in items if p.reference_date >= start_date]
        if end_date:
            items = [p for p in items if p.reference_date <= end_date]
        items.sort(key=lambda p: (p.reference_date, p.series_code), reverse=True)
        return items[:limit]

    async def get_latest_rates(self) -> list[LatestRateItem]:
        grouped: dict[str, list[IndicatorPoint]] = defaultdict(list)
        for pt in self._points.values():
            grouped[pt.series_code].append(pt)

        rates: list[LatestRateItem] = []
        for code in sorted(grouped):
            ordered = sorted(grouped[code], key=lambda p: p.reference_date)
            latest = ordered[-1]
            previous = ordered[-2] if len(ordered) >= 2 else None
            variation = None
            if previous and previous.value != 0:
                variation = round(((latest.value - previous.value) / previous.value) * 100.0, 2)
            rates.append(
                LatestRateItem(
                    series_code=latest.series_code,
                    series_name=latest.series_name,
                    reference_date=latest.reference_date,
                    value=latest.value,
                    previous_value=previous.value if previous else None,
                    variation_pct=variation,
                    unit=latest.unit,
                )
            )
        return rates

    async def count_records(self) -> int:
        return len(self._points)

    async def save_rpa_run(self, summary: RpaRunSummary) -> None:
        self._runs.append(summary)

    async def list_rpa_runs(self, limit: int = 10) -> list[RpaRunSummary]:
        return list(reversed(self._runs[-limit:]))


class AsyncpgIndicatorRepository(IndicatorRepository):
    """Repositorio PostgreSQL 16 assincrono usando pool nativo asyncpg."""

    def __init__(self, database_url: str) -> None:
        self.database_url = database_url
        self._pool: asyncpg.Pool | None = None

    async def connect(self) -> None:
        self._pool = await asyncpg.create_pool(dsn=self.database_url, min_size=2, max_size=10)

    async def close(self) -> None:
        if self._pool is not None:
            await self._pool.close()
            self._pool = None

    def _require_pool(self) -> asyncpg.Pool:
        if self._pool is None:
            raise RuntimeError("Pool asyncpg nao inicializado.")
        return self._pool

    async def upsert_indicators(self, points: list[IndicatorPoint]) -> int:
        if not points:
            return 0
        pool = self._require_pool()
        sql = """
            INSERT INTO economic_indicators (
                series_code, series_name, bcb_series_id, reference_date, value, unit, source, collected_at
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
            ON CONFLICT (series_code, reference_date) DO UPDATE SET
                value = EXCLUDED.value,
                source = EXCLUDED.source,
                collected_at = EXCLUDED.collected_at
        """
        rows = [
            (
                p.series_code,
                p.series_name,
                p.bcb_series_id,
                p.reference_date,
                p.value,
                p.unit,
                p.source,
                p.collected_at,
            )
            for p in points
        ]
        async with pool.acquire() as conn:
            await conn.executemany(sql, rows)
        return len(rows)

    async def list_indicators(
        self,
        series_code: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
        limit: int = 100,
    ) -> list[IndicatorPoint]:
        pool = self._require_pool()
        clauses: list[str] = []
        params: list[object] = []

        if series_code:
            params.append(series_code.strip().upper())
            clauses.append(f"series_code = ${len(params)}")
        if start_date:
            params.append(start_date)
            clauses.append(f"reference_date >= ${len(params)}")
        if end_date:
            params.append(end_date)
            clauses.append(f"reference_date <= ${len(params)}")

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        sql = f"""
            SELECT series_code, series_name, bcb_series_id, reference_date, value, unit, source, collected_at
            FROM economic_indicators
            {where}
            ORDER BY reference_date DESC, series_code ASC
            LIMIT ${len(params)}
        """
        async with pool.acquire() as conn:
            records = await conn.fetch(sql, *params)

        return [
            IndicatorPoint(
                series_code=r["series_code"],
                series_name=r["series_name"],
                bcb_series_id=r["bcb_series_id"],
                reference_date=r["reference_date"],
                value=float(r["value"]),
                unit=r["unit"],
                source=r["source"],
                collected_at=r["collected_at"],
            )
            for r in records
        ]

    async def get_latest_rates(self) -> list[LatestRateItem]:
        all_points = await self.list_indicators(limit=500)
        temp = InMemoryIndicatorRepository(all_points)
        return await temp.get_latest_rates()

    async def count_records(self) -> int:
        pool = self._require_pool()
        async with pool.acquire() as conn:
            return int(await conn.fetchval("SELECT COUNT(*) FROM economic_indicators"))

    async def save_rpa_run(self, summary: RpaRunSummary) -> None:
        pool = self._require_pool()
        sql = """
            INSERT INTO rpa_executions (
                run_id, status, records_collected, quality_passed, report_path, screenshot_path, started_at, finished_at
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
        """
        async with pool.acquire() as conn:
            await conn.execute(
                sql,
                summary.run_id,
                summary.status,
                summary.records_collected,
                summary.quality_passed,
                summary.report_path,
                summary.screenshot_path,
                summary.started_at,
                summary.finished_at,
            )

    async def list_rpa_runs(self, limit: int = 10) -> list[RpaRunSummary]:
        pool = self._require_pool()
        sql = """
            SELECT run_id, status, records_collected, quality_passed, report_path, screenshot_path, started_at, finished_at
            FROM rpa_executions
            ORDER BY started_at DESC
            LIMIT $1
        """
        async with pool.acquire() as conn:
            records = await conn.fetch(sql, limit)
        return [
            RpaRunSummary(
                run_id=r["run_id"],
                status=r["status"],
                source_mode="live_bcb",
                records_collected=r["records_collected"],
                quality_passed=r["quality_passed"],
                report_path=r["report_path"],
                screenshot_path=r["screenshot_path"],
                started_at=r["started_at"],
                finished_at=r["finished_at"],
            )
            for r in records
        ]
