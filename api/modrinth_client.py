"""Connettore reale per Modrinth API v2 (lettura progetti e notifiche)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import requests

from config.settings import AppSettings

from .base import ConnectorResult, InboxEvent, ProjectItem

MODRINTH_BASE_URL = "https://api.modrinth.com/v2"
USER_AGENT = "ModGest/1.0 (local-desktop; python-requests)"
TIMEOUT_SECONDS = 15


class ModrinthClient:
    """Client HTTP reale per Modrinth API v2."""

    def __init__(self, settings: AppSettings) -> None:
        self.settings = settings

    def _headers(self) -> Dict[str, str]:
        headers = {
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        }
        if self.settings.modrinth_api_key:
            headers["Authorization"] = self.settings.modrinth_api_key
        return headers

    def _resolve_user(self) -> Optional[Dict[str, Any]]:
        headers = self._headers()
        if self.settings.modrinth_username:
            resp = requests.get(
                f"{MODRINTH_BASE_URL}/user/{self.settings.modrinth_username}",
                headers=headers,
                timeout=TIMEOUT_SECONDS,
            )
            if resp.status_code == 200:
                return resp.json()
            if resp.status_code == 404:
                raise ValueError(f"Utente Modrinth '{self.settings.modrinth_username}' non trovato.")
            raise RuntimeError(f"Modrinth HTTP {resp.status_code}: {resp.text[:160]}")

        if self.settings.modrinth_api_key:
            resp = requests.get(
                f"{MODRINTH_BASE_URL}/user",
                headers=headers,
                timeout=TIMEOUT_SECONDS,
            )
            if resp.status_code == 200:
                return resp.json()
            if resp.status_code in (401, 403):
                raise PermissionError("API Key Modrinth non valida o scaduta.")
            raise RuntimeError(f"Modrinth HTTP {resp.status_code}: {resp.text[:160]}")

        return None

    def fetch(self) -> ConnectorResult:
        has_config = bool(self.settings.modrinth_username or self.settings.modrinth_api_key)
        if not has_config:
            return ConnectorResult(
                platform="modrinth",
                mode="unconfigured",
                ok=False,
                message="Non collegato. Inserisci username o API Key Modrinth in Impostazioni.",
                items=[],
                events=[],
            )

        try:
            user = self._resolve_user()
            if not user:
                raise ValueError("Impossibile risolvere il profilo Modrinth.")

            user_id = user.get("id") or user.get("username")
            username = user.get("username") or self.settings.modrinth_username

            resp = requests.get(
                f"{MODRINTH_BASE_URL}/user/{user_id}/projects",
                headers=self._headers(),
                timeout=TIMEOUT_SECONDS,
            )
            if resp.status_code != 200:
                raise RuntimeError(f"Errore lettura progetti Modrinth (HTTP {resp.status_code}).")

            raw_projects = resp.json() or []
            items: List[ProjectItem] = [self._map_project(p) for p in raw_projects]

            events: List[InboxEvent] = []
            if self.settings.modrinth_api_key:
                events = self._fetch_notifications(str(user_id))

            return ConnectorResult(
                platform="modrinth",
                mode="live",
                ok=True,
                message=f"Connesso a Modrinth come @{username} ({len(items)} progetti).",
                items=items,
                events=events,
            )
        except Exception as exc:
            return ConnectorResult(
                platform="modrinth",
                mode="error",
                ok=False,
                message=f"Errore Modrinth: {exc}",
                items=[],
                events=[],
            )

    def _fetch_notifications(self, user_id: str) -> List[InboxEvent]:
        try:
            resp = requests.get(
                f"{MODRINTH_BASE_URL}/user/{user_id}/notifications",
                headers=self._headers(),
                timeout=TIMEOUT_SECONDS,
            )
            if resp.status_code != 200:
                return []
            raw = resp.json() or []
            events: List[InboxEvent] = []
            for notif in raw[:15]:
                if notif.get("read"):
                    continue
                link = notif.get("link") or ""
                if link and link.startswith("/"):
                    link = f"https://modrinth.com{link}"
                events.append(
                    InboxEvent(
                        id=f"mr-notif-{notif.get('id', '')}",
                        platform="modrinth",
                        event_type=notif.get("type") or "comment",
                        title=notif.get("title") or "Notifica Modrinth",
                        body=notif.get("text") or "Nuovo aggiornamento su Modrinth.",
                        sender="Modrinth",
                        url=link,
                        created_at=notif.get("created") or "",
                        source="live",
                    )
                )
            return events
        except requests.RequestException:
            return []

    def test_connection(self) -> Dict[str, Any]:
        if not (self.settings.modrinth_username or self.settings.modrinth_api_key):
            return {
                "ok": False,
                "mode": "unconfigured",
                "message": "Inserisci almeno lo username Modrinth o una API Key.",
            }
        try:
            user = self._resolve_user()
            username = (user or {}).get("username", self.settings.modrinth_username)
            auth_note = " (con API Key)" if self.settings.modrinth_api_key else " (profilo pubblico)"
            return {
                "ok": True,
                "mode": "live",
                "message": f"Connesso come @{username}{auth_note}.",
            }
        except Exception as exc:
            return {"ok": False, "mode": "error", "message": str(exc)}

    @staticmethod
    def _map_project(raw: Dict[str, Any]) -> ProjectItem:
        project_type = raw.get("project_type") or "mod"
        raw_id = str(raw.get("id") or "")
        slug = str(raw.get("slug") or raw_id)
        body_text = str(raw.get("body") or "")
        summary = str(raw.get("description") or "")
        downloads = int(raw.get("downloads") or 0)
        followers = int(raw.get("followers") or 0)
        loaders = list(raw.get("loaders") or [])
        game_versions = list(raw.get("game_versions") or [])
        categories = list(raw.get("categories") or [])
        additional_categories = list(raw.get("additional_categories") or [])
        all_cats = sorted(set(categories + additional_categories))

        url_segment = project_type if project_type in {"mod", "datapack", "resourcepack", "modpack", "shader", "plugin"} else "mod"
        public_url = f"https://modrinth.com/{url_segment}/{slug}" if slug else ""

        return ProjectItem(
            id=f"mr-{raw_id or slug}",
            platform="modrinth",
            title=raw.get("title") or slug or "Progetto senza nome",
            item_type=project_type,
            summary=summary,
            body_markdown=body_text,
            description_length=max(len(body_text), len(summary)),
            url=public_url,
            icon_url=raw.get("icon_url") or "",
            platforms=["modrinth"],
            platform_urls={"modrinth": public_url} if public_url else {},
            platform_ids={"modrinth": raw_id or slug},
            platform_stats={"modrinth": {"downloads": downloads, "followers": followers, "orders": 0}},
            downloads=downloads,
            followers=followers,
            categories=all_cats,
            loaders=loaders,
            game_versions=game_versions,
            published_at=raw.get("published") or "",
            updated_at=raw.get("updated") or "",
            status=raw.get("status") or "active",
            source="live",
            trend_points=[],
        )
