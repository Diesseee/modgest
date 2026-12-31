"""Gestione configurazione locale di ModGest.

Include:
- Bot Telegram preimpostato (non richiesto all'utente in Impostazioni)
- Sezione 'Creazione Pagine' con valori di default personalizzabili per nuovi progetti
- Credenziali reali Modrinth, CurseForge e Fiverr salvate solo in locale (config/config.json)
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    def load_dotenv(*_args: Any, **_kwargs: Any) -> bool:
        return False

APP_NAME = "ModGest"

# Bot Telegram preimpostato di ModGest
PRESET_TELEGRAM_BOT_TOKEN = "9058837781:AAHhfFy_Yk3iyR-pHO_HuvkFZd1HnbLg1JE"
PRESET_TELEGRAM_CHAT_ID = "9058837781"

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_DIR = BASE_DIR / "config"
CONFIG_FILE = CONFIG_DIR / "config.json"
DATA_STORE_FILE = CONFIG_DIR / "data_store.json"
ENV_FILE = BASE_DIR / ".env"

SECRET_FIELDS = {
    "modrinth_api_key",
    "curseforge_api_key",
    "fiverr_api_key",
    "fiverr_webhook_secret",
    "fiverr_imap_password",
    "telegram_bot_token",
}

VALID_THEMES = {"dark", "light", "system"}
VALID_ACCENTS = {"modrinth", "curseforge", "blue"}
VALID_FIVERR_MODES = {"auto", "api", "imap", "webhook", "manual"}


@dataclass
class AppSettings:
    """Configurazione tipizzata di ModGest."""

    # Tema e aspetto
    theme: str = "system"
    accent: str = "modrinth"

    # Modrinth (API v2)
    modrinth_username: str = ""
    modrinth_api_key: str = ""

    # CurseForge (API v1 - Eternal)
    curseforge_api_key: str = ""
    curseforge_username: str = ""

    # Fiverr (API/endpoint, IMAP email ufficiali, Webhook, Manuale/CSV)
    fiverr_mode: str = "auto"
    fiverr_api_key: str = ""
    fiverr_api_endpoint: str = ""
    fiverr_webhook_secret: str = ""
    fiverr_imap_host: str = "imap.gmail.com"
    fiverr_imap_port: int = 993
    fiverr_imap_user: str = ""
    fiverr_imap_password: str = ""
    fiverr_imap_sender_filter: str = "fiverr.com"

    # Telegram preimpostato (non esposto come configurazione utente)
    telegram_bot_token: str = PRESET_TELEGRAM_BOT_TOKEN
    telegram_chat_id: str = PRESET_TELEGRAM_CHAT_ID

    # Preferenze analisi
    target_mc_version: str = "1.21.4"
    auto_notify_new_events: bool = True

    def normalized(self) -> "AppSettings":
        """Normalizza valori e garantisce la presenza del bot Telegram preimpostato."""
        self.theme = self.theme if self.theme in VALID_THEMES else "system"
        self.accent = self.accent if self.accent in VALID_ACCENTS else "modrinth"
        self.fiverr_mode = self.fiverr_mode if self.fiverr_mode in VALID_FIVERR_MODES else "auto"

        self.modrinth_username = (self.modrinth_username or "").strip()
        self.modrinth_api_key = (self.modrinth_api_key or "").strip()
        self.curseforge_api_key = (self.curseforge_api_key or "").strip()
        self.curseforge_username = (self.curseforge_username or "").strip()
        self.fiverr_api_key = (self.fiverr_api_key or "").strip()
        self.fiverr_api_endpoint = (self.fiverr_api_endpoint or "").strip()
        self.fiverr_webhook_secret = (self.fiverr_webhook_secret or "").strip()
        self.fiverr_imap_host = (self.fiverr_imap_host or "imap.gmail.com").strip()
        try:
            self.fiverr_imap_port = max(1, min(65535, int(self.fiverr_imap_port)))
        except (TypeError, ValueError):
            self.fiverr_imap_port = 993
        self.fiverr_imap_user = (self.fiverr_imap_user or "").strip()
        self.fiverr_imap_password = (self.fiverr_imap_password or "").strip()
        self.fiverr_imap_sender_filter = (self.fiverr_imap_sender_filter or "fiverr.com").strip()

        # Bot Telegram sempre preimpostato
        self.telegram_bot_token = (self.telegram_bot_token or PRESET_TELEGRAM_BOT_TOKEN).strip()
        self.telegram_chat_id = (self.telegram_chat_id or PRESET_TELEGRAM_CHAT_ID).strip()

        self.target_mc_version = (self.target_mc_version or "1.21.4").strip()
        self.auto_notify_new_events = bool(self.auto_notify_new_events)
        return self

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def to_masked_dict(self) -> Dict[str, Any]:
        """Restituisce una copia sicura senza esporre token/segreti al browser."""
        data = asdict(self)
        for key in SECRET_FIELDS:
            data[key] = mask_secret(data.get(key) or "")
        # Non inviare nemmeno token/chat_id Telegram modificabili alla UI
        data.pop("telegram_bot_token", None)
        data.pop("telegram_chat_id", None)
        return data

    def presence_flags(self) -> Dict[str, bool]:
        return {
            "modrinth_username": bool(self.modrinth_username),
            "modrinth_api_key": bool(self.modrinth_api_key),
            "curseforge_api_key": bool(self.curseforge_api_key),
            "curseforge_username": bool(self.curseforge_username),
            "fiverr_api_key": bool(self.fiverr_api_key),
            "fiverr_api_endpoint": bool(self.fiverr_api_endpoint),
            "fiverr_imap": bool(self.fiverr_imap_user and self.fiverr_imap_password),
            "fiverr_webhook_secret": bool(self.fiverr_webhook_secret),
            "telegram_preset": bool(self.telegram_bot_token and self.telegram_chat_id),
        }


def mask_secret(value: str) -> str:
    if not value:
        return ""
    if len(value) <= 6:
        return "•" * len(value)
    return ("•" * 8) + value[-4:]


def _apply_env_defaults(raw: Dict[str, Any]) -> Dict[str, Any]:
    if ENV_FILE.exists():
        load_dotenv(ENV_FILE, override=False)

    env_map = {
        "theme": "APP_THEME",
        "accent": "APP_ACCENT",
        "modrinth_username": "MODRINTH_USERNAME",
        "modrinth_api_key": "MODRINTH_API_KEY",
        "curseforge_api_key": "CURSEFORGE_API_KEY",
        "curseforge_username": "CURSEFORGE_USERNAME",
        "fiverr_mode": "FIVERR_MODE",
        "fiverr_api_key": "FIVERR_API_KEY",
        "fiverr_api_endpoint": "FIVERR_API_ENDPOINT",
        "fiverr_webhook_secret": "FIVERR_WEBHOOK_SECRET",
        "fiverr_imap_host": "FIVERR_IMAP_HOST",
        "fiverr_imap_port": "FIVERR_IMAP_PORT",
        "fiverr_imap_user": "FIVERR_IMAP_USER",
        "fiverr_imap_password": "FIVERR_IMAP_PASSWORD",
        "fiverr_imap_sender_filter": "FIVERR_IMAP_SENDER_FILTER",
        "target_mc_version": "TARGET_MC_VERSION",
    }

    merged = dict(raw)
    for field_name, env_name in env_map.items():
        if not merged.get(field_name):
            env_val = os.getenv(env_name)
            if env_val is not None and env_val.strip() != "":
                merged[field_name] = env_val.strip()

    # Bot Telegram sempre preimpostato (override solo se assente)
    merged.setdefault("telegram_bot_token", PRESET_TELEGRAM_BOT_TOKEN)
    merged.setdefault("telegram_chat_id", PRESET_TELEGRAM_CHAT_ID)
    return merged


def load_settings() -> AppSettings:
    raw: Dict[str, Any] = {}
    if CONFIG_FILE.exists():
        try:
            loaded = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                raw = loaded
        except (OSError, json.JSONDecodeError):
            raw = {}

    merged = _apply_env_defaults(raw)
    valid_keys = {f for f in AppSettings.__dataclass_fields__}
    filtered = {k: v for k, v in merged.items() if k in valid_keys}
    return AppSettings(**filtered).normalized()


def save_settings(settings: AppSettings) -> AppSettings:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    normalized = settings.normalized()
    payload = json.dumps(normalized.to_dict(), indent=2, ensure_ascii=False)
    tmp_file = CONFIG_FILE.with_suffix(".tmp")
    tmp_file.write_text(payload, encoding="utf-8")
    tmp_file.replace(CONFIG_FILE)
    try:
        os.chmod(CONFIG_FILE, 0o600)
    except OSError:
        pass
    return normalized


def merge_settings_update(current: AppSettings, updates: Dict[str, Any]) -> AppSettings:
    data = current.to_dict()
    valid_keys = set(AppSettings.__dataclass_fields__.keys())
    locked_fields = {"telegram_bot_token", "telegram_chat_id"}
    for key, value in updates.items():
        if key not in valid_keys or key in locked_fields:
            continue
        if key in SECRET_FIELDS and isinstance(value, str) and value.startswith("••••"):
            continue
        data[key] = value
    return AppSettings(**data).normalized()
