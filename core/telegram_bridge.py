"""Ponte reale con Telegram Bot API (preimpostato in ModGest).

Usa il token e l'ID bot preconfigurati in config/settings.py.
"""

from __future__ import annotations

import html
import uuid
from datetime import datetime, timezone
from typing import Any, Dict

import requests

from config.settings import AppSettings
from core.storage import LocalStorage

TELEGRAM_API_BASE = "https://api.telegram.org"
TIMEOUT_SECONDS = 10


class TelegramBridge:
    """Client Bot API di Telegram con cronologia persistita."""

    def __init__(self, settings: AppSettings, storage: LocalStorage) -> None:
        self.settings = settings
        self.storage = storage

    @property
    def is_configured(self) -> bool:
        return bool(self.settings.telegram_bot_token and self.settings.telegram_chat_id)

    def _bot_url(self, method: str) -> str:
        return f"{TELEGRAM_API_BASE}/bot{self.settings.telegram_bot_token}/{method}"

    def test_connection(self) -> Dict[str, Any]:
        """Verifica validita' del token chiamando getMe."""
        if not self.settings.telegram_bot_token:
            return {
                "ok": False,
                "mode": "unconfigured",
                "message": "Inserisci Telegram Bot Token per collegare il bot.",
            }
        try:
            resp = requests.get(self._bot_url("getMe"), timeout=TIMEOUT_SECONDS)
            data = resp.json() if resp.content else {}
            if resp.status_code == 200 and data.get("ok"):
                bot_user = (data.get("result") or {}).get("username", "bot")
                if self.settings.telegram_chat_id:
                    return {
                        "ok": True,
                        "mode": "live",
                        "message": f"Bot @{bot_user} attivo e Chat ID configurato.",
                    }
                return {
                    "ok": False,
                    "mode": "partial",
                    "message": f"Bot @{bot_user} attivo, ma manca il Telegram Chat ID.",
                }
            return {
                "ok": False,
                "mode": "error",
                "message": f"Telegram API errore: {data.get('description') or resp.status_code}",
            }
        except requests.RequestException as exc:
            return {"ok": False, "mode": "error", "message": f"Errore rete Telegram: {exc}"}

    def send_message(
        self,
        text_html: str,
        category: str = "system",
        title: str = "Notifica",
        plain_preview: str = "",
    ) -> Dict[str, Any]:
        """Invia un messaggio reale HTML su Telegram."""
        if not self.is_configured:
            return {
                "ok": False,
                "mode": "unconfigured",
                "message": "Configura Telegram Bot Token e Chat ID nelle Impostazioni per inviare messaggi reali.",
            }

        entry: Dict[str, Any] = {
            "id": f"tg-{uuid.uuid4().hex[:8]}",
            "category": category,
            "title": title,
            "preview": (plain_preview or text_html)
            .replace("<b>", "")
            .replace("</b>", "")
            .replace("<i>", "")
            .replace("</i>", "")[:500],
            "created_at": datetime.now(timezone.utc).isoformat(),
            "chat_id": self.settings.telegram_chat_id,
            "status": "error",
            "detail": "",
        }

        try:
            resp = requests.post(
                self._bot_url("sendMessage"),
                json={
                    "chat_id": self.settings.telegram_chat_id,
                    "text": text_html[:4000],
                    "parse_mode": "HTML",
                    "disable_web_page_preview": True,
                },
                timeout=TIMEOUT_SECONDS,
            )
            data = resp.json() if resp.content else {}
            if resp.status_code == 200 and data.get("ok"):
                entry["status"] = "sent"
                entry["detail"] = "Inviato correttamente al Bot Telegram."
                self.storage.append_telegram_log(entry)
                return {"ok": True, "mode": "live", "entry": entry}

            entry["status"] = "error"
            desc = str(data.get("description") or f"HTTP {resp.status_code}")
            if "bots can't send messages to bots" in desc.lower():
                desc = (
                    "Telegram ha rifiutato l'invio: l'ID 9058837781 corrisponde all'ID del bot stesso "
                    "(un bot non puo' scrivere a se stesso). Serve il tuo Chat ID personale."
                )
            entry["detail"] = desc
            self.storage.append_telegram_log(entry)
            return {"ok": False, "mode": "error", "message": desc, "entry": entry}
        except requests.RequestException as exc:
            entry["status"] = "error"
            entry["detail"] = f"Errore rete: {exc}"
            self.storage.append_telegram_log(entry)
            return {"ok": False, "mode": "error", "message": entry["detail"], "entry": entry}

    def send_test_message(self) -> Dict[str, Any]:
        ts = datetime.now().strftime("%d/%m/%Y %H:%M")
        text = (
            "<b>ModGest — Test Connessione</b>\n"
            "Il ponte Telegram preimpostato funziona correttamente.\n"
            f"<i>Timestamp: {html.escape(ts)}</i>"
        )
        return self.send_message(
            text_html=text,
            category="test",
            title="Test Invio Istantaneo",
            plain_preview=f"Test connessione ModGest ({ts}).",
        )

    def send_status_report(self, analysis: Dict[str, Any]) -> Dict[str, Any]:
        summary = analysis.get("summary") or {}
        top = (analysis.get("top_performers") or [])[:3]
        audit = (analysis.get("audit_items") or [])[:3]

        lines = [
            "<b>ModGest — Report Stato Progetti</b>",
            f"• Progetti monitorati: <b>{summary.get('total_projects', 0)}</b>",
            f"• Download Mod/Pack: <b>{int(summary.get('total_downloads', 0)):,}</b>".replace(",", "."),
            f"• Follower / Like: <b>{int(summary.get('total_followers', 0)):,}</b>".replace(",", "."),
            f"• Ordini Fiverr: <b>{summary.get('fiverr_orders', 0)}</b> ({summary.get('active_orders', 0)} attivi)",
            f"• Health Score medio: <b>{summary.get('avg_health_score', 0)}/100</b>",
        ]

        if top:
            lines.append("\n<b>Top Performer:</b>")
            for p in top:
                lines.append(
                    f"  – {html.escape(str(p.get('title', '')))} "
                    f"({html.escape(str(p.get('platform', '')).capitalize())}, score {p.get('growth_score', 0)})"
                )

        if audit:
            lines.append("\n<b>Priorita' Audit:</b>")
            for a in audit:
                lines.append(
                    f"  – [{html.escape(str(a.get('severity', '')).upper())}] "
                    f"{html.escape(str(a.get('project_title', '')))}: {html.escape(str(a.get('title', '')))}"
                )

        return self.send_message(
            text_html="\n".join(lines),
            category="report",
            title="Report Stato Progetti",
        )

    def forward_notification(self, source: str, title: str, body: str, url: str = "") -> Dict[str, Any]:
        src_label = html.escape(source.capitalize())
        safe_title = html.escape(title)
        safe_body = html.escape(body[:1200])
        parts = [
            f"<b>[{src_label}] {safe_title}</b>",
            safe_body,
        ]
        if url:
            parts.append(f'<a href="{html.escape(url, quote=True)}">Apri su {src_label}</a>')
        return self.send_message(
            text_html="\n\n".join(parts),
            category=source.lower(),
            title=title,
            plain_preview=f"[{source.capitalize()}] {title}: {body[:240]}",
        )
