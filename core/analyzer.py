"""Motore di analisi e audit per Modrinth, CurseForge e Fiverr.

Calcola metriche normalizzate:
- downloads_per_day: ritmo medio di crescita (download o view / giorni dall'uscita)
- growth_score (0-100): forza di trazione relativa nel portfolio
- engagement_ratio (%): follower/download (o (ordini*4 + salvataggi)/view per Fiverr)
- potential_score (0-100): premia progetti con alto engagement ma visibilita' ancora bassa
- health_score (0-100): stato qualitativo di metadata, aggiornamenti e conversione
"""

from __future__ import annotations

import statistics
from typing import Any, Dict, List, Tuple

from api.base import ProjectItem, days_since_iso


def _version_tuple(version_str: str) -> Tuple[int, ...]:
    nums: List[int] = []
    for part in str(version_str).strip().split("."):
        if part.isdigit():
            nums.append(int(part))
        else:
            break
    return tuple(nums) if nums else (0,)


def _is_version_current(game_versions: List[str], target_mc_version: str) -> bool:
    if not game_versions:
        return False
    target = _version_tuple(target_mc_version)
    return any(_version_tuple(v) >= target for v in game_versions)


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


class ProjectAnalyzer:
    """Analizza tutti i progetti e genera ranking, segmenti e consigli pratici."""

    def __init__(self, target_mc_version: str = "1.21.4") -> None:
        self.target_mc_version = target_mc_version or "1.21.4"

    def analyze(self, items: List[ProjectItem]) -> Dict[str, Any]:
        if not items:
            return {
                "summary": self._empty_summary(),
                "projects": [],
                "top_performers": [],
                "potential_projects": [],
                "audit_items": [],
                "platform_breakdown": {},
            }

        # 1. Calcolo metriche grezze
        raw_rates: List[float] = []
        raw_engagements: List[float] = []
        raw_visibilities: List[float] = []

        for item in items:
            age_days = days_since_iso(item.published_at)
            if item.platform == "fiverr":
                base_rate = (item.downloads / age_days) + (item.orders * 1.6)
                engagement = ((item.followers + item.orders * 3.5) / max(item.downloads, 1)) * 100.0
                visibility = float(item.downloads)
            else:
                base_rate = item.downloads / age_days
                engagement = (item.followers / max(item.downloads, 1)) * 100.0
                visibility = float(item.downloads)

            item.downloads_per_day = round(base_rate, 2)
            item.engagement_ratio = round(engagement, 2)
            raw_rates.append(base_rate)
            raw_engagements.append(engagement)
            raw_visibilities.append(visibility)

        max_rate = max(raw_rates) or 1.0
        median_visibility = statistics.median(raw_visibilities) if raw_visibilities else 1.0
        avg_engagement = statistics.mean(raw_engagements) if raw_engagements else 1.0

        # 2. Normalizzazione score e Audit regole
        audit_items: List[Dict[str, Any]] = []
        for item in items:
            # Growth Score: 65% ritmo giornaliero relativo + 35% volume/ordini
            if item.platform == "fiverr":
                volume_factor = min(100.0, (item.orders / max(1, max(i.orders for i in items))) * 100.0)
            else:
                max_dl = max((i.downloads for i in items), default=1) or 1
                volume_factor = min(100.0, (item.downloads / max_dl) * 100.0)

            rate_norm = (item.downloads_per_day / max_rate) * 100.0
            item.growth_score = round(_clamp(rate_norm * 0.65 + volume_factor * 0.35), 1)

            # Potential Score: alto quando engagement > media e visibilita' ancora bassa
            eng_rel = item.engagement_ratio / max(avg_engagement, 0.1)
            if item.downloads <= median_visibility * 1.15:
                vis_bonus = 1.35
            else:
                vis_bonus = 0.72
            recency_days = days_since_iso(item.updated_at)
            recency_bonus = 1.12 if recency_days <= 45 else 0.9
            item.potential_score = round(_clamp(eng_rel * 48.0 * vis_bonus * recency_bonus), 1)

            # Audit specifico
            issues = self._audit_project(item, recency_days)
            item.audit_issues = issues

            penalty = sum(
                22 if iss["severity"] == "alta" else 12 if iss["severity"] == "media" else 6
                for iss in issues
            )
            item.health_score = int(_clamp(100 - penalty, 15, 100))

            for iss in issues:
                audit_items.append({
                    "project_id": item.id,
                    "project_title": item.title,
                    "platform": item.platform,
                    "url": item.url,
                    **iss,
                })

        # 3. Smistamento in segmenti chiari (Top / Potenziale / Da Migliorare)
        by_growth = sorted(items, key=lambda x: x.growth_score, reverse=True)
        top_ids = {p.id for p in by_growth[:max(1, min(3, len(items)))]}

        potential_candidates = sorted(
            [p for p in items if p.id not in top_ids],
            key=lambda x: x.potential_score,
            reverse=True,
        )
        potential_ids = {
            p.id for p in potential_candidates
            if p.potential_score >= 45
        }
        if not potential_ids and potential_candidates:
            potential_ids.add(potential_candidates[0].id)

        for item in items:
            if item.id in top_ids:
                item.segment = "top"
            elif item.id in potential_ids:
                item.segment = "potenziale"
            elif item.health_score < 78 or any(i["severity"] == "alta" for i in item.audit_issues):
                item.segment = "migliorare"
            else:
                item.segment = "normale"

        top_performers = [p.to_dict() for p in by_growth[:4]]
        potential_projects = [
            p.to_dict()
            for p in sorted(items, key=lambda x: x.potential_score, reverse=True)
            if p.id not in top_ids
        ][:4]

        # Priorita' audit: alta -> media -> bassa
        severity_rank = {"alta": 0, "media": 1, "bassa": 2}
        audit_items.sort(key=lambda a: (severity_rank.get(a["severity"], 3), a["project_title"]))

        # 4. Riepilogo KPI e breakdown piattaforme
        breakdown = self._platform_breakdown(items)
        total_downloads = sum(i.downloads for i in items if i.platform != "fiverr")
        total_followers = sum(i.followers for i in items if i.platform != "fiverr")
        total_fiverr_views = sum(i.downloads for i in items if i.platform == "fiverr")
        total_fiverr_orders = sum(i.orders for i in items if i.platform == "fiverr")
        active_orders = sum(i.active_orders for i in items if i.platform == "fiverr")
        avg_health = round(statistics.mean(i.health_score for i in items), 1)

        return {
            "summary": {
                "total_projects": len(items),
                "total_downloads": total_downloads,
                "total_followers": total_followers,
                "fiverr_views": total_fiverr_views,
                "fiverr_orders": total_fiverr_orders,
                "active_orders": active_orders,
                "avg_health_score": avg_health,
                "high_priority_issues": sum(1 for a in audit_items if a["severity"] == "alta"),
                "target_mc_version": self.target_mc_version,
            },
            "projects": [p.to_dict() for p in by_growth],
            "top_performers": top_performers,
            "potential_projects": potential_projects,
            "audit_items": audit_items,
            "platform_breakdown": breakdown,
        }

    def _audit_project(self, item: ProjectItem, recency_days: int) -> List[Dict[str, str]]:
        issues: List[Dict[str, str]] = []

        if item.platform in {"modrinth", "curseforge", "both"}:
            if item.description_length < 320:
                issues.append({
                    "severity": "alta",
                    "code": "short_description",
                    "title": "Descrizione troppo corta",
                    "recommendation": "Aggiungi screenshot, feature principali, dipendenze e FAQ per migliorare la conversione download.",
                })
            if len(item.categories) < 2:
                issues.append({
                    "severity": "media",
                    "code": "missing_tags",
                    "title": "Poche categorie o tag",
                    "recommendation": "Imposta almeno 2–3 categorie pertinenti per aumentare la visibilita' nella ricerca interna.",
                })
            if item.game_versions and not _is_version_current(item.game_versions, self.target_mc_version):
                issues.append({
                    "severity": "alta",
                    "code": "outdated_version",
                    "title": f"Non aggiornato a {self.target_mc_version}",
                    "recommendation": f"Pubblica una build compatibile con Minecraft {self.target_mc_version} per intercettare il traffico recente.",
                })
            if recency_days > 90:
                issues.append({
                    "severity": "media",
                    "code": "stale_update",
                    "title": f"Ultimo update {recency_days} giorni fa",
                    "recommendation": "Rilascia un changelog di manutenzione o aggiorna la pagina progetto per riattivare la posizione nel feed.",
                })
            if len(item.loaders) == 1 and item.item_type == "mod":
                issues.append({
                    "severity": "bassa",
                    "code": "single_loader",
                    "title": f"Solo loader {item.loaders[0].capitalize()}",
                    "recommendation": "Valuta un port multi-loader (es. Architectury / Fabric + NeoForge) per raddoppiare il pubblico potenziale.",
                })
        else:
            # Regole specifiche per Fiverr
            if item.description_length < 400:
                issues.append({
                    "severity": "alta",
                    "code": "gig_short_copy",
                    "title": "Descrizione gig sintetica",
                    "recommendation": "Espandi pacchetti Basic/Standard/Premium, tempi di consegna e cosa include la consegna.",
                })
            if item.delivery_days > 5:
                issues.append({
                    "severity": "media",
                    "code": "slow_delivery",
                    "title": f"Consegna lenta ({item.delivery_days} giorni)",
                    "recommendation": "Offri una consegna base in 3–4 giorni (o un extra rapido) per migliorare il ranking Fiverr.",
                })
            if item.price_usd > 0 and item.price_usd < 30 and item.rating >= 4.7 and item.reviews_count >= 5:
                issues.append({
                    "severity": "media",
                    "code": "underpriced_gig",
                    "title": "Prezzo base potenzialmente basso",
                    "recommendation": f"Con rating {item.rating:.1f}★ e {item.reviews_count} recensioni puoi testare +15/+20% sul pacchetto Standard.",
                })
            if recency_days > 60:
                issues.append({
                    "severity": "media",
                    "code": "gig_stale",
                    "title": f"Gig non ottimizzato da {recency_days} giorni",
                    "recommendation": "Aggiorna immagini portfolio, FAQ e parole chiave per stimolare nuove impressions.",
                })
            if item.downloads >= 500 and (item.orders / max(item.downloads, 1)) < 0.008:
                issues.append({
                    "severity": "bassa",
                    "code": "low_conversion",
                    "title": "Conversione view→ordini migliorabile",
                    "recommendation": "Migliora la copertina (thumbnail ad alto contrasto) e aggiungi un breve video demo del servizio.",
                })

        return issues

    @staticmethod
    def _platform_breakdown(items: List[ProjectItem]) -> Dict[str, Dict[str, Any]]:
        result: Dict[str, Dict[str, Any]] = {}
        for platform in ("modrinth", "curseforge", "fiverr"):
            subset = [i for i in items if platform in (i.platforms or [i.platform])]
            dl_sum = 0
            fl_sum = 0
            ord_sum = 0
            for i in subset:
                st = (i.platform_stats or {}).get(platform)
                if st:
                    dl_sum += int(st.get("downloads", 0))
                    fl_sum += int(st.get("followers", 0))
                    ord_sum += int(st.get("orders", 0))
                elif i.platform == platform:
                    dl_sum += i.downloads
                    fl_sum += i.followers
                    ord_sum += i.orders
            result[platform] = {
                "count": len(subset),
                "downloads_or_views": dl_sum,
                "followers_or_saves": fl_sum,
                "orders": ord_sum,
                "avg_health": round(statistics.mean(i.health_score for i in subset), 1) if subset else 0.0,
            }
        return result

    @staticmethod
    def _empty_summary() -> Dict[str, Any]:
        return {
            "total_projects": 0,
            "total_downloads": 0,
            "total_followers": 0,
            "fiverr_views": 0,
            "fiverr_orders": 0,
            "active_orders": 0,
            "avg_health_score": 0.0,
            "high_priority_issues": 0,
            "target_mc_version": "1.21.4",
        }
