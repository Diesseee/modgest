"""Persistenza locale in JSON per log Telegram, gig Fiverr, idee e snapshot scan."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from config.settings import CONFIG_DIR, DATA_STORE_FILE


def _default_store() -> Dict[str, Any]:
    return {
        "last_scan_at": "",
        "telegram_logs": [],
        "fiverr_gigs": [],
        "saved_ideas": [],
        "seen_event_ids": [],
        "inbox_events": [],
    }


class LocalStorage:
    """Archivio locale semplice e sicuro con scrittura atomica."""

    def __init__(self, path: Path = DATA_STORE_FILE) -> None:
        self.path = path

    def _read(self) -> Dict[str, Any]:
        if not self.path.exists():
            return _default_store()
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                return _default_store()
            base = _default_store()
            base.update(data)
            return base
        except (OSError, json.JSONDecodeError):
            return _default_store()

    def _write(self, data: Dict[str, Any]) -> None:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)

    # --- Ultima sincronizzazione ---
    def get_last_scan_at(self) -> str:
        return str(self._read().get("last_scan_at") or "")

    def set_last_scan_at(self, iso_timestamp: str | None = None) -> str:
        ts = iso_timestamp or datetime.now(timezone.utc).isoformat()
        data = self._read()
        data["last_scan_at"] = ts
        self._write(data)
        return ts

    # --- Telegram logs ---
    def append_telegram_log(self, entry: Dict[str, Any], max_items: int = 120) -> Dict[str, Any]:
        data = self._read()
        logs: List[Dict[str, Any]] = list(data.get("telegram_logs") or [])
        logs.insert(0, entry)
        data["telegram_logs"] = logs[:max_items]
        self._write(data)
        return entry

    def get_telegram_logs(self, limit: int = 100) -> List[Dict[str, Any]]:
        logs = list(self._read().get("telegram_logs") or [])
        return logs[:limit]

    def clear_telegram_logs(self) -> None:
        data = self._read()
        data["telegram_logs"] = []
        self._write(data)

    # --- Fiverr gig manuali / CSV ---
    def load_fiverr_gigs(self) -> List[Dict[str, Any]]:
        return list(self._read().get("fiverr_gigs") or [])

    def save_fiverr_gigs(self, gigs: List[Dict[str, Any]]) -> None:
        data = self._read()
        data["fiverr_gigs"] = gigs
        self._write(data)

    # --- Eventi Inbox recenti ---
    def save_inbox_events(self, events: List[Dict[str, Any]], max_items: int = 40) -> None:
        data = self._read()
        data["inbox_events"] = events[:max_items]
        self._write(data)

    def get_inbox_events(self, limit: int = 25) -> List[Dict[str, Any]]:
        return list(self._read().get("inbox_events") or [])[:limit]

    def mark_event_seen(self, event_id: str) -> bool:
        """Registra un evento come gia' notificato. Ritorna True se era nuovo."""
        data = self._read()
        seen = list(data.get("seen_event_ids") or [])
        if event_id in seen:
            return False
        seen.insert(0, event_id)
        data["seen_event_ids"] = seen[:300]
        self._write(data)
        return True

    # --- Idee salvate ---
    def get_saved_ideas(self) -> List[Dict[str, Any]]:
        return list(self._read().get("saved_ideas") or [])

    def save_idea(self, idea: Dict[str, Any]) -> Dict[str, Any]:
        data = self._read()
        ideas = [i for i in (data.get("saved_ideas") or []) if i.get("id") != idea.get("id")]
        ideas.insert(0, idea)
        data["saved_ideas"] = ideas[:50]
        self._write(data)
        return idea

    def delete_idea(self, idea_id: str) -> bool:
        data = self._read()
        ideas = list(data.get("saved_ideas") or [])
        filtered = [i for i in ideas if i.get("id") != idea_id]
        if len(filtered) == len(ideas):
            return False
        data["saved_ideas"] = filtered
        self._write(data)
        return True
