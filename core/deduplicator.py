"""Deduplicazione automatica dei progetti presenti sia su Modrinth sia su CurseForge."""

from __future__ import annotations

import re
from typing import Dict, List

from api.base import ProjectItem


def _norm_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (value or "").lower())


def _extract_slug(url: str) -> str:
    if not url:
        return ""
    cleaned = url.rstrip("/").split("/")[-1]
    return _norm_key(cleaned)


def merge_duplicate_projects(items: List[ProjectItem]) -> List[ProjectItem]:
    """Unisce in un solo elemento i progetti presenti sia su Modrinth sia su CurseForge."""
    merged: List[ProjectItem] = []
    by_title: Dict[str, ProjectItem] = {}
    by_slug: Dict[str, ProjectItem] = {}

    for item in items:
        if item.platform == "fiverr":
            merged.append(item)
            continue

        t_key = _norm_key(item.title)
        s_key = _extract_slug(item.url)
        existing = by_title.get(t_key) or (by_slug.get(s_key) if len(s_key) >= 3 else None)

        if existing is None or existing.platform == item.platform:
            merged.append(item)
            if t_key:
                by_title[t_key] = item
            if len(s_key) >= 3:
                by_slug[s_key] = item
            continue

        for plat in item.platforms:
            if plat not in existing.platforms:
                existing.platforms.append(plat)
        existing.platforms = sorted(
            set(existing.platforms),
            key=lambda p: {"modrinth": 0, "curseforge": 1}.get(p, 2),
        )
        existing.platform = "both" if len(existing.platforms) > 1 else existing.platforms[0]

        existing.platform_urls.update(item.platform_urls)
        existing.platform_ids.update(item.platform_ids)
        existing.platform_stats.update(item.platform_stats)

        existing.downloads = sum(s.get("downloads", 0) for s in existing.platform_stats.values())
        existing.followers = sum(s.get("followers", 0) for s in existing.platform_stats.values())
        existing.orders = sum(s.get("orders", 0) for s in existing.platform_stats.values())

        existing.categories = sorted(set(existing.categories + item.categories))
        existing.loaders = sorted(set(existing.loaders + item.loaders))
        existing.game_versions = sorted(set(existing.game_versions + item.game_versions))

        if len(item.summary) > len(existing.summary):
            existing.summary = item.summary
        if not existing.icon_url and item.icon_url:
            existing.icon_url = item.icon_url
        existing.description_length = max(existing.description_length, item.description_length)

        if item.published_at and (not existing.published_at or item.published_at < existing.published_at):
            existing.published_at = item.published_at
        if item.updated_at and (not existing.updated_at or item.updated_at > existing.updated_at):
            existing.updated_at = item.updated_at

        if not existing.url and item.url:
            existing.url = item.url

        if t_key:
            by_title[t_key] = existing
        if len(s_key) >= 3:
            by_slug[s_key] = existing

    return merged
