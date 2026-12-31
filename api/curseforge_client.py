"""Connettore reale per CurseForge API v1 (Eternal) — basta Username + API Key/Token."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import requests

from config.settings import AppSettings

from .base import ConnectorResult, ProjectItem

CURSEFORGE_BASE_URL = "https://api.curseforge.com/v1"
MINECRAFT_GAME_ID = 432
TIMEOUT_SECONDS = 12


class CurseForgeClient:
    """Client HTTP reale per CurseForge API v1."""

    def __init__(self, settings: AppSettings) -> None:
        self.settings = settings

    def _headers(self) -> Dict[str, str]:
        return {
            "Accept": "application/json",
            "x-api-key": self.settings.curseforge_api_key,
            "User-Agent": "ModGest/1.0",
        }

    def _resolve_author_id(self, username: str) -> Optional[int]:
        if username.isdigit():
            return int(username)

        target = username.strip().lower()
        for sort_field in (2, 3):
            for index in (0, 50):
                resp = requests.get(
                    f"{CURSEFORGE_BASE_URL}/mods/search",
                    headers=self._headers(),
                    params={
                        "gameId": MINECRAFT_GAME_ID,
                        "searchFilter": username,
                        "pageSize": 50,
                        "index": index,
                        "sortField": sort_field,
                        "sortOrder": "desc",
                    },
                    timeout=TIMEOUT_SECONDS,
                )
                if resp.status_code in (401, 403):
                    raise PermissionError(
                        "API Key/Token CurseForge rifiutata (401/403). Usa la Core API Key di console.curseforge.com."
                    )
                if resp.status_code != 200:
                    raise RuntimeError(f"CurseForge HTTP {resp.status_code}: {resp.text[:160]}")

                mods = (resp.json() or {}).get("data") or []
                for mod in mods:
                    for author in mod.get("authors") or []:
                        if (author.get("name") or "").strip().lower() == target and author.get("id"):
                            return int(author["id"])
                if len(mods) < 50:
                    break
        return None

    def fetch(self) -> ConnectorResult:
        if not self.settings.curseforge_api_key:
            return ConnectorResult(
                platform="curseforge",
                mode="unconfigured",
                ok=False,
                message="Non collegato. Inserisci API Token / Key e Username CurseForge in Impostazioni.",
                items=[],
                events=[],
            )

        username = self.settings.curseforge_username
        if not username:
            return ConnectorResult(
                platform="curseforge",
                mode="unconfigured",
                ok=False,
                message="Inserisci il tuo Username CurseForge in Impostazioni.",
                items=[],
                events=[],
            )

        try:
            author_id = self._resolve_author_id(username)
            if author_id is not None:
                resp = requests.get(
                    f"{CURSEFORGE_BASE_URL}/mods/search",
                    headers=self._headers(),
                    params={
                        "gameId": MINECRAFT_GAME_ID,
                        "authorId": author_id,
                        "pageSize": 50,
                        "sortField": 2,
                        "sortOrder": "desc",
                    },
                    timeout=TIMEOUT_SECONDS,
                )
                if resp.status_code in (401, 403):
                    raise PermissionError(
                        "API Key/Token CurseForge rifiutata (401/403). Usa la Core API Key di console.curseforge.com."
                    )
                if resp.status_code != 200:
                    raise RuntimeError(f"CurseForge HTTP {resp.status_code}: {resp.text[:160]}")
                raw_mods = (resp.json() or {}).get("data") or []
            else:
                raw_mods = []

            items = [self._map_mod(m) for m in raw_mods]
            if not items:
                return ConnectorResult(
                    platform="curseforge",
                    mode="live",
                    ok=True,
                    message=f"Connesso a CurseForge, ma non risultano progetti Minecraft pubblicati per '{username}'.",
                    items=[],
                )

            return ConnectorResult(
                platform="curseforge",
                mode="live",
                ok=True,
                message=f"Connesso a CurseForge come {username} ({len(items)} progetti).",
                items=items,
            )
        except Exception as exc:
            return ConnectorResult(
                platform="curseforge",
                mode="error",
                ok=False,
                message=f"Errore CurseForge: {exc}",
                items=[],
                events=[],
            )

    def test_connection(self) -> Dict[str, Any]:
        if not self.settings.curseforge_api_key:
            return {
                "ok": False,
                "mode": "unconfigured",
                "message": "CurseForge API Token / Key non inserita.",
            }
        try:
            resp = requests.get(
                f"{CURSEFORGE_BASE_URL}/games/{MINECRAFT_GAME_ID}",
                headers=self._headers(),
                timeout=TIMEOUT_SECONDS,
            )
            if resp.status_code in (401, 403):
                return {
                    "ok": False,
                    "mode": "error",
                    "message": "API Key/Token rifiutata (401/403). Usa la Core API Key generata su console.curseforge.com.",
                }
            if resp.status_code != 200:
                return {"ok": False, "mode": "error", "message": f"CurseForge HTTP {resp.status_code}."}

            username = self.settings.curseforge_username
            if not username:
                return {
                    "ok": False,
                    "mode": "partial",
                    "message": "API Key valida! Inserisci anche il tuo Username CurseForge.",
                }

            author_id = self._resolve_author_id(username)
            if author_id is not None:
                return {
                    "ok": True,
                    "mode": "live",
                    "message": f"Connesso! Profilo '{username}' rilevato automaticamente.",
                }
            return {
                "ok": True,
                "mode": "live",
                "message": f"API Key valida per '{username}' (nessun progetto Minecraft trovato ancora con questo username).",
            }
        except requests.RequestException as exc:
            return {"ok": False, "mode": "error", "message": f"Errore rete: {exc}"}

    @staticmethod
    def _map_mod(raw: Dict[str, Any]) -> ProjectItem:
        class_id = raw.get("classId")
        item_type = {
            6: "mod",
            4471: "modpack",
            12: "resourcepack",
            6945: "datapack",
        }.get(class_id, "mod")

        raw_id = str(raw.get("id") or "")
        latest_indexes = raw.get("latestFilesIndexes") or []
        game_versions = sorted({str(idx.get("gameVersion")) for idx in latest_indexes if idx.get("gameVersion")})
        loader_map = {1: "forge", 4: "fabric", 5: "quilt", 6: "neoforge"}
        loaders = sorted({loader_map[idx.get("modLoader")] for idx in latest_indexes if idx.get("modLoader") in loader_map})

        categories = sorted({(c.get("slug") or c.get("name") or "").lower() for c in (raw.get("categories") or []) if c.get("name") or c.get("slug")})
        links = raw.get("links") or {}
        logo = raw.get("logo") or {}
        downloads = int(raw.get("downloadCount") or 0)
        thumbs = int(raw.get("thumbsUpCount") or 0)
        summary = str(raw.get("summary") or "")
        url = str(links.get("websiteUrl") or "")

        return ProjectItem(
            id=f"cf-{raw_id}",
            platform="curseforge",
            title=raw.get("name") or "Progetto CurseForge",
            item_type=item_type,
            summary=summary,
            description_length=len(summary),
            url=url,
            icon_url=logo.get("thumbnailUrl") or "",
            platforms=["curseforge"],
            platform_urls={"curseforge": url} if url else {},
            platform_ids={"curseforge": raw_id},
            platform_stats={"curseforge": {"downloads": downloads, "followers": thumbs, "orders": 0}},
            downloads=downloads,
            followers=thumbs,
            categories=categories,
            loaders=loaders,
            game_versions=game_versions,
            published_at=raw.get("dateCreated") or "",
            updated_at=raw.get("dateModified") or raw.get("dateReleased") or "",
            status="active",
            source="live",
            trend_points=[],
        )
