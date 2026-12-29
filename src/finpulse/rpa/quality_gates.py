from __future__ import annotations

from collections import defaultdict

from finpulse.rpa.bcb_client import CATALOG_BY_CODE, SERIES_CATALOG
from finpulse.schemas import IndicatorPoint, QualityCheckResult


def run_quality_gates(points: list[IndicatorPoint]) -> tuple[bool, list[QualityCheckResult]]:
    grouped: dict[str, list[IndicatorPoint]] = defaultdict(list)
    for pt in points:
        grouped[pt.series_code].append(pt)

    results: list[QualityCheckResult] = []

    for spec in SERIES_CATALOG:
        series_points = sorted(grouped.get(spec.code, []), key=lambda p: p.reference_date)

        if not series_points:
            results.append(
                QualityCheckResult(
                    check_name="completeness",
                    series_code=spec.code,
                    passed=False,
                    detail=f"Sem dados coletados para {spec.code}.",
                )
            )
            continue

        results.append(
            QualityCheckResult(
                check_name="completeness",
                series_code=spec.code,
                passed=True,
                detail=f"{len(series_points)} pontos ate {series_points[-1].reference_date.isoformat()}.",
            )
        )

        out_of_bounds = [
            p for p in series_points if p.value < spec.min_bound or p.value > spec.max_bound
        ]
        if out_of_bounds:
            bad = out_of_bounds[-1]
            results.append(
                QualityCheckResult(
                    check_name="bounds_check",
                    series_code=spec.code,
                    passed=False,
                    detail=(
                        f"Valor fora da faixa [{spec.min_bound}, {spec.max_bound}]: "
                        f"{bad.value} em {bad.reference_date.isoformat()}."
                    ),
                )
            )
        else:
            results.append(
                QualityCheckResult(
                    check_name="bounds_check",
                    series_code=spec.code,
                    passed=True,
                    detail=f"Valores dentro de [{spec.min_bound}, {spec.max_bound}].",
                )
            )

        max_jump_seen = 0.0
        anomaly_detail = ""
        unit_label = "p.p." if spec.jump_mode == "abs_diff" else "%"
        for prev, curr in zip(series_points, series_points[1:], strict=False):
            if spec.jump_mode == "abs_diff":
                jump = abs(curr.value - prev.value)
            else:
                if prev.value == 0:
                    continue
                jump = abs((curr.value - prev.value) / prev.value) * 100.0
            max_jump_seen = max(max_jump_seen, jump)
            if jump > spec.max_step_change:
                anomaly_detail = (
                    f"Variacao de {jump:.2f}{unit_label} entre {prev.reference_date} ({prev.value}) "
                    f"e {curr.reference_date} ({curr.value}); limite {spec.max_step_change}{unit_label}."
                )
                break

        results.append(
            QualityCheckResult(
                check_name="anomaly_jump",
                series_code=spec.code,
                passed=not bool(anomaly_detail),
                detail=anomaly_detail or f"Variacao maxima: {max_jump_seen:.2f}{unit_label}.",
            )
        )

    for code in grouped:
        if code not in CATALOG_BY_CODE:
            results.append(
                QualityCheckResult(
                    check_name="known_series",
                    series_code=code,
                    passed=False,
                    detail=f"Serie fora do catalogo: {code}.",
                )
            )

    return all(r.passed for r in results), results
