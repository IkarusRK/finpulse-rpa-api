from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from finpulse.schemas import IndicatorPoint, QualityCheckResult

HEADER_FILL = PatternFill(start_color="0F2C59", end_color="0F2C59", fill_type="solid")
HEADER_FONT = Font(color="FFFFFF", bold=True, size=11)
PASS_FILL = PatternFill(start_color="D8F3DC", end_color="D8F3DC", fill_type="solid")
FAIL_FILL = PatternFill(start_color="FFD6D6", end_color="FFD6D6", fill_type="solid")


def _style_sheet(ws) -> None:
    for col_idx in range(1, ws.max_column + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center")
        col_letter = get_column_letter(col_idx)
        max_len = max(
            len(str(ws.cell(row=r, column=col_idx).value or ""))
            for r in range(1, ws.max_row + 1)
        )
        ws.column_dimensions[col_letter].width = min(max_len + 4, 42)
    ws.freeze_panes = "A2"


def build_report_workbook(
    points: list[IndicatorPoint],
    quality_checks: list[QualityCheckResult],
) -> Workbook:
    """Constroi workbook Excel multi-abas (Resumo Executivo, Serie Historica, Quality Gates)."""
    wb = Workbook()

    # Aba 1: Resumo Executivo
    ws_summary = wb.active
    assert ws_summary is not None
    ws_summary.title = "Resumo_Executivo"
    ws_summary.append(
        ["Codigo", "Indicador", "Ultima_Data", "Ultimo_Valor", "Valor_Anterior", "Variacao_%", "Unidade", "Fonte"]
    )

    grouped: dict[str, list[IndicatorPoint]] = defaultdict(list)
    for pt in points:
        grouped[pt.series_code].append(pt)

    for code in sorted(grouped):
        ordered = sorted(grouped[code], key=lambda p: p.reference_date)
        latest = ordered[-1]
        previous = ordered[-2] if len(ordered) >= 2 else None
        variation = None
        if previous and previous.value != 0:
            variation = round(((latest.value - previous.value) / previous.value) * 100.0, 2)
        ws_summary.append(
            [
                latest.series_code,
                latest.series_name,
                latest.reference_date.isoformat(),
                latest.value,
                previous.value if previous else None,
                variation,
                latest.unit,
                latest.source,
            ]
        )
    _style_sheet(ws_summary)

    # Aba 2: Serie Historica Completa
    ws_history = wb.create_sheet(title="Serie_Historica")
    ws_history.append(["Codigo", "Indicador", "BCB_SGS_ID", "Data_Referencia", "Valor", "Unidade", "Fonte"])
    for pt in sorted(points, key=lambda p: (p.series_code, p.reference_date), reverse=True):
        ws_history.append(
            [
                pt.series_code,
                pt.series_name,
                pt.bcb_series_id,
                pt.reference_date.isoformat(),
                pt.value,
                pt.unit,
                pt.source,
            ]
        )
    _style_sheet(ws_history)

    # Aba 3: Quality Gates
    ws_qa = wb.create_sheet(title="Quality_Gates")
    ws_qa.append(["Gate", "Serie", "Status", "Detalhes"])
    for chk in quality_checks:
        ws_qa.append([chk.check_name, chk.series_code, "PASS" if chk.passed else "FAIL", chk.detail])
        status_cell = ws_qa.cell(row=ws_qa.max_row, column=3)
        status_cell.fill = PASS_FILL if chk.passed else FAIL_FILL
        status_cell.alignment = Alignment(horizontal="center")
    _style_sheet(ws_qa)

    return wb


def generate_excel_report(
    points: list[IndicatorPoint],
    quality_checks: list[QualityCheckResult],
    output_dir: Path,
    filename_prefix: str = "finpulse_indicadores",
) -> Path:
    """Salva relatorio Excel formatado em disco e retorna o caminho gerado."""
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    path = output_dir / f"{filename_prefix}_{stamp}.xlsx"
    wb = build_report_workbook(points, quality_checks)
    wb.save(path)
    return path


def generate_excel_bytes(
    points: list[IndicatorPoint],
    quality_checks: list[QualityCheckResult],
) -> bytes:
    """Serializa o relatorio Excel em memoria para download direto via FastAPI."""
    wb = build_report_workbook(points, quality_checks)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
