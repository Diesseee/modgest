"""Modelli dati condivisi per uniformare Modrinth, CurseForge e Fiverr in ModGest."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def days_since_iso(iso_str: Optional[str]) -> int:
    """Calcola quanti giorni sono passati da una data ISO-8601."""
    if not iso_str:
        return 30
    try:
        cleaned = iso_str.replace("Z", "+00:00")
        dt = datetime.fromisoformat(cleaned)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        delta = datetime.now(timezone.utc) - dt
        return max(1, delta.days)
    except (ValueError, TypeError):
        return 30


@dataclass
class ProjectItem:
    """Progetto o gig normalizzato (con supporto multi-piattaforma senza doppioni)."""

    id: str
    platform: str                  # "modrinth" | "curseforge" | "both" | "fiverr"
    title: str
    item_type: str                 # "mod" | "datapack" | "resourcepack" | "modpack" | "gig"
    summary: str = ""
    body_markdown: str = ""        # Descrizione completa (da Modrinth se disponibile)
    description_length: int = 0
    url: str = ""
    icon_url: str = ""

    # Collegamenti e ID multi-piattaforma (evita doppioni tra Modrinth e CurseForge)
    platforms: List[str] = field(default_factory=list)
    platform_urls: Dict[str, str] = field(default_factory=dict)
    platform_ids: Dict[str, str] = field(default_factory=dict)
    platform_stats: Dict[str, Dict[str, int]] = field(default_factory=dict)

    # Metriche principali (aggregate se il progetto e' presente su piu' piattaforme)
    downloads: int = 0             # Per Fiverr: impressions/views
    followers: int = 0             # Per CurseForge: likes/thumbsUp | Per Fiverr: salvataggi
    orders: int = 0                # Specifico Fiverr
    active_orders: int = 0
    rating: float = 0.0
    reviews_count: int = 0
    price_usd: float = 0.0
    delivery_days: int = 0
    response_rate: float = 0.0

    # Metadata
    categories: List[str] = field(default_factory=list)
    loaders: List[str] = field(default_factory=list)
    game_versions: List[str] = field(default_factory=list)
    published_at: str = ""
    updated_at: str = ""
    status: str = "active"
    source: str = "live"

    trend_points: List[int] = field(default_factory=list)

    # Campi calcolati dall'analyzer
    growth_score: float = 0.0
    downloads_per_day: float = 0.0
    engagement_ratio: float = 0.0
    potential_score: float = 0.0
    health_score: int = 0
    segment: str = "normale"
    audit_issues: List[Dict[str, str]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.platforms and self.platform and self.platform != "both":
            self.platforms = [self.platform]
        if not self.platform_urls and self.url and self.platform != "both":
            self.platform_urls = {self.platform: self.url}
        if not self.platform_stats and self.platform != "both":
            self.platform_stats = {
                self.platform: {
                    "downloads": self.downloads,
                    "followers": self.followers,
                    "orders": self.orders,
                }
            }

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class InboxEvent:
    """Notifica o messaggio proveniente dalle piattaforme."""

    id: str
    platform: str
    event_type: str
    title: str
    body: str
    sender: str = ""
    url: str = ""
    created_at: str = field(default_factory=utc_now_iso)
    source: str = "live"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ConnectorResult:
    """Risultato uniforme restituito da ogni connettore."""

    platform: str
    mode: str
    ok: bool
    message: str
    items: List[ProjectItem] = field(default_factory=list)
    events: List[InboxEvent] = field(default_factory=list)
    checked_at: str = field(default_factory=utc_now_iso)

    def to_status_dict(self) -> Dict[str, Any]:
        return {
            "platform": self.platform,
            "mode": self.mode,
            "ok": self.ok,
            "message": self.message,
            "count": len(self.items),
            "events_count": len(self.events),
            "checked_at": self.checked_at,
        }
