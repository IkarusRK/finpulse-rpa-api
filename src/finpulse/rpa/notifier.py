from __future__ import annotations

import logging
from typing import Any

import httpx

from finpulse.schemas import RpaRunSummary

logger = logging.getLogger("finpulse.rpa.notifier")


def build_discord_payload(summary: RpaRunSummary) -> dict[str, Any]:
    color = 0x22C55E if summary.quality_passed else 0xEF4444
    return {
        "embeds": [
            {
                "title": f"FinPulse RPA — Execucao {summary.run_id}",
                "color": color,
                "fields": [
                    {"name": "Status", "value": summary.status.upper(), "inline": True},
                    {"name": "Modo", "value": summary.source_mode, "inline": True},
                    {"name": "Registros", "value": str(summary.records_collected), "inline": True},
                    {
                        "name": "Quality Gates",
                        "value": "APROVADO" if summary.quality_passed else "ALERTA",
                        "inline": True,
                    },
                ],
                "footer": {"text": f"Relatorio: {summary.report_path or 'N/A'}"},
            }
        ]
    }


def build_slack_payload(summary: RpaRunSummary) -> dict[str, Any]:
    badge = "OK" if summary.quality_passed else "ALERTA"
    return {
        "text": (
            f"*FinPulse RPA* (`{summary.run_id}`) — Status: *{summary.status.upper()}* | "
            f"Quality Gates: *{badge}* | Registros: *{summary.records_collected}* | "
            f"Modo: `{summary.source_mode}`"
        )
    }


class WebhookNotifier:
    """Envia alertas opcionais de execucao RPA para Discord e/ou Slack."""

    def __init__(self, discord_url: str = "", slack_url: str = "", timeout: float = 10.0) -> None:
        self.discord_url = discord_url.strip()
        self.slack_url = slack_url.strip()
        self.timeout = timeout

    async def notify(self, summary: RpaRunSummary) -> list[str]:
        sent_to: list[str] = []
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            if self.discord_url:
                resp = await client.post(self.discord_url, json=build_discord_payload(summary))
                resp.raise_for_status()
                sent_to.append("discord")
            if self.slack_url:
                resp = await client.post(self.slack_url, json=build_slack_payload(summary))
                resp.raise_for_status()
                sent_to.append("slack")
        if sent_to:
            logger.info("Notificacoes RPA enviadas para: %s", ", ".join(sent_to))
        return sent_to
