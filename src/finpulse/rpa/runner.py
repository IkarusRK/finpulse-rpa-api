from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from datetime import UTC, datetime
from uuid import uuid4

from finpulse.config import Settings
from finpulse.logging_config import configure_logging
from finpulse.rpa.bcb_client import BcbSgsClient, build_offline_snapshot
from finpulse.rpa.excel_reporter import generate_excel_report
from finpulse.rpa.notifier import WebhookNotifier
from finpulse.rpa.playwright_collector import render_audit_snapshot
from finpulse.rpa.quality_gates import run_quality_gates
from finpulse.schemas import IndicatorPoint, RpaRunSummary

logger = logging.getLogger("finpulse.rpa.runner")


async def run_rpa_pipeline(
    settings: Settings,
    *,
    offline_only: bool = False,
    capture_screenshot: bool | None = None,
    send_notifications: bool = True,
) -> tuple[list[IndicatorPoint], RpaRunSummary]:
    """Executa pipeline RPA completo: Coleta BCB -> Quality Gates -> Excel -> Playwright -> Webhook."""
    started_at = datetime.now(UTC)
    run_id = f"rpa-{started_at.strftime('%Y%m%d-%H%M%S')}-{uuid4().hex[:6]}"

    if offline_only:
        points = build_offline_snapshot()
        source_mode = "offline_snapshot"
    else:
        client = BcbSgsClient(timeout_seconds=settings.bcb_timeout_seconds)
        points, source_mode = await client.collect_all(limit=10, allow_offline_fallback=True)

    quality_passed, checks = run_quality_gates(points)

    report_path = generate_excel_report(
        points=points,
        quality_checks=checks,
        output_dir=settings.rpa_output_dir / "reports",
    )

    should_capture = (
        settings.rpa_enable_playwright_capture
        if capture_screenshot is None
        else capture_screenshot
    )
    _, screenshot_path = await render_audit_snapshot(
        points=points,
        quality_checks=checks,
        output_dir=settings.rpa_output_dir / "screenshots",
        run_id=run_id,
        capture_screenshot=should_capture,
    )

    finished_at = datetime.now(UTC)
    summary = RpaRunSummary(
        run_id=run_id,
        status="success" if quality_passed else "warning",
        source_mode="live_bcb" if source_mode == "live_bcb" else "offline_snapshot",
        records_collected=len(points),
        quality_passed=quality_passed,
        quality_checks=checks,
        report_path=str(report_path),
        screenshot_path=str(screenshot_path) if screenshot_path else None,
        started_at=started_at,
        finished_at=finished_at,
    )

    if send_notifications and (settings.discord_webhook_url or settings.slack_webhook_url):
        notifier = WebhookNotifier(
            discord_url=settings.discord_webhook_url,
            slack_url=settings.slack_webhook_url,
        )
        try:
            await notifier.notify(summary)
        except Exception as exc:
            logger.warning("Falha ao enviar webhook de notificacao: %s", exc)

    return points, summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Executa o pipeline RPA FinPulse (BCB + Quality Gates + Excel).")
    parser.add_argument("--offline", action="store_true", help="Usa snapshot deterministico sem acesso externo.")
    parser.add_argument("--screenshot", action="store_true", help="Ativa captura visual via Playwright.")
    args = parser.parse_args(argv)

    settings = Settings()
    configure_logging(settings.log_level)
    _, summary = asyncio.run(
        run_rpa_pipeline(
            settings,
            offline_only=args.offline,
            capture_screenshot=True if args.screenshot else None,
        )
    )
    print(summary.model_dump_json(indent=2))
    return 0 if summary.quality_passed else 2


if __name__ == "__main__":
    sys.exit(main())
