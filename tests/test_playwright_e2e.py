from __future__ import annotations

from pathlib import Path

import pytest

from finpulse.rpa.bcb_client import build_offline_snapshot
from finpulse.rpa.playwright_collector import build_executive_html, render_audit_snapshot
from finpulse.rpa.quality_gates import run_quality_gates


@pytest.mark.asyncio
async def test_audit_html_snapshot_always_generated(tmp_path: Path) -> None:
    points = build_offline_snapshot()
    _, checks = run_quality_gates(points)

    html = build_executive_html(points, checks, run_id="test-run-01")
    assert "USD_PTAX" in html
    assert "SELIC" in html
    assert "Quality Gate" in html

    html_path, _ = await render_audit_snapshot(
        points,
        checks,
        output_dir=tmp_path,
        run_id="test-run-01",
        capture_screenshot=False,
    )
    assert html_path.exists()
    assert "test-run-01" in html_path.read_text(encoding="utf-8")
