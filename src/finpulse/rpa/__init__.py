"""Camada RPA: coleta BCB SGS, Quality Gates, Playwright, relatorios Excel e notificacoes."""

from .bcb_client import SERIES_CATALOG, BcbSgsClient, build_offline_snapshot
from .excel_reporter import generate_excel_report
from .notifier import WebhookNotifier
from .playwright_collector import render_audit_snapshot
from .quality_gates import run_quality_gates

__all__ = [
    "BcbSgsClient",
    "SERIES_CATALOG",
    "WebhookNotifier",
    "build_offline_snapshot",
    "generate_excel_report",
    "render_audit_snapshot",
    "run_quality_gates",
]
