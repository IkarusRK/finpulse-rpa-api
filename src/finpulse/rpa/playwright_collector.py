from __future__ import annotations

import logging
from collections import defaultdict
from datetime import UTC, datetime
from html import escape
from pathlib import Path

from finpulse.schemas import IndicatorPoint, QualityCheckResult

logger = logging.getLogger("finpulse.rpa.playwright")


def build_executive_html(
    points: list[IndicatorPoint],
    quality_checks: list[QualityCheckResult],
    run_id: str,
) -> str:
    """Renderiza painel HTML executivo para auditoria visual e captura Playwright."""
    grouped: dict[str, list[IndicatorPoint]] = defaultdict(list)
    for pt in points:
        grouped[pt.series_code].append(pt)

    cards_html: list[str] = []
    for code in sorted(grouped):
        ordered = sorted(grouped[code], key=lambda p: p.reference_date)
        latest = ordered[-1]
        cards_html.append(
            f"""
            <div class="card" data-series="{escape(code)}">
              <div class="code">{escape(code)}</div>
              <div class="name">{escape(latest.series_name)}</div>
              <div class="value">{latest.value:.4f} <span>{escape(latest.unit)}</span></div>
              <div class="meta">Ref.: {latest.reference_date.isoformat()} | Fonte: {escape(latest.source)}</div>
            </div>
            """
        )

    qa_rows = "\n".join(
        f"<tr><td>{escape(c.check_name)}</td><td>{escape(c.series_code)}</td>"
        f"<td class='{'pass' if c.passed else 'fail'}'>{'PASS' if c.passed else 'FAIL'}</td>"
        f"<td>{escape(c.detail)}</td></tr>"
        for c in quality_checks
    )

    generated_at = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8" />
  <title>FinPulse Audit Snapshot — {escape(run_id)}</title>
  <style>
    body {{ font-family: 'Segoe UI', Arial, sans-serif; background: #0b1220; color: #e2e8f0; margin: 0; padding: 32px; }}
    h1 {{ margin: 0 0 6px; font-size: 24px; color: #38bdf8; }}
    .sub {{ color: #94a3b8; font-size: 13px; margin-bottom: 24px; }}
    .grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin-bottom: 26px; }}
    .card {{ background: #131f33; border: 1px solid #1e293b; border-radius: 10px; padding: 16px; }}
    .code {{ font-size: 11px; letter-spacing: 0.08em; color: #38bdf8; font-weight: 700; }}
    .name {{ font-size: 13px; color: #cbd5e1; margin: 4px 0 10px; }}
    .value {{ font-size: 24px; font-weight: 700; color: #f8fafc; }}
    .value span {{ font-size: 13px; color: #94a3b8; font-weight: 400; }}
    .meta {{ font-size: 11px; color: #64748b; margin-top: 8px; }}
    table {{ width: 100%; border-collapse: collapse; background: #131f33; border-radius: 10px; overflow: hidden; }}
    th, td {{ text-align: left; padding: 10px 12px; border-bottom: 1px solid #1e293b; font-size: 13px; }}
    th {{ background: #17253d; color: #93c5fd; }}
    .pass {{ color: #4ade80; font-weight: 700; }}
    .fail {{ color: #f87171; font-weight: 700; }}
  </style>
</head>
<body>
  <h1>FinPulse RPA — Evidencia de Coleta Economica</h1>
  <div class="sub">Run ID: {escape(run_id)} | Gerado em: {generated_at}</div>
  <div class="grid">{''.join(cards_html)}</div>
  <table>
    <thead><tr><th>Quality Gate</th><th>Serie</th><th>Status</th><th>Detalhes</th></tr></thead>
    <tbody>{qa_rows}</tbody>
  </table>
</body>
</html>"""


async def render_audit_snapshot(
    points: list[IndicatorPoint],
    quality_checks: list[QualityCheckResult],
    output_dir: Path,
    run_id: str,
    capture_screenshot: bool = True,
) -> tuple[Path, Path | None]:
    """Salva evidencia HTML e, quando Playwright estiver disponivel, captura screenshot PNG headless."""
    output_dir.mkdir(parents=True, exist_ok=True)
    html_path = output_dir / f"audit_{run_id}.html"
    html_content = build_executive_html(points, quality_checks, run_id)
    html_path.write_text(html_content, encoding="utf-8")

    if not capture_screenshot:
        return html_path, None

    try:
        from playwright.async_api import async_playwright
    except ImportError:
        logger.info("Playwright nao instalado; mantendo apenas evidencia HTML em %s.", html_path)
        return html_path, None

    screenshot_path = output_dir / f"audit_{run_id}.png"
    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            try:
                page = await browser.new_page(viewport={"width": 1280, "height": 760})
                await page.set_content(html_content, wait_until="load")
                await page.screenshot(path=str(screenshot_path), full_page=True)
            finally:
                await browser.close()
        return html_path, screenshot_path
    except Exception as exc:
        logger.warning("Captura Playwright falhou (%s); evidencia HTML preservada.", exc)
        return html_path, None
