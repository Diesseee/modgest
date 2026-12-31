"""Generatore intelligente di idee per progetti reali e nuovi pack accattivanti."""

from __future__ import annotations

import random
import uuid
from collections import Counter
from typing import Any, Dict, List

# Matrice creativa per generare pack sempre nuovi e accattivanti ad ogni refresh
_PACK_PREFIXES = [
    "Echoes of",
    "Ashen",
    "Prism",
    "Chrono",
    "Velvet",
    "Ironbound",
    "Shattered",
    "Solstice",
    "Driftwood",
    "Starlit",
    "Cobalt",
    "Aetherfall",
    "Wildroot",
    "Hollow",
    "Clockwork",
    "Sunspire",
]

_PACK_SUBJECTS = [
    "Frontiers",
    "Relics",
    "Horizons",
    "Lanterns",
    "Abyss",
    "Sanctuary",
    "Outpost",
    "Foundry",
    "Canopy",
    "Tempest",
    "Vanguard",
    "Arcadia",
    "Monolith",
    "Harbor",
]

_PACK_TYPES = [
    ("Modpack Vanilla+", "Vanilla+ snello con worldgen curato, suoni ambientali e zero bloat."),
    ("Modpack Optimization", "Focus FPS estremi, shader pronti e tempi di caricamento ultra-rapidi."),
    ("Datapack Avventura", "Dungeon procedurali, mini-boss stagionali e loot table compatibili con server vanilla."),
    ("Modpack Cozy Survival", "Agricoltura estesa, arredi, cucina, stagioni e ritmi rilassati per SMP."),
    ("Modpack RPG & Quest", "Progressione a classi, skill tree, relic uniche e quest guidate."),
    ("Resource Pack Tematico", "UI ridisegnata, icone coerenti, font puliti e palette ad alto contrasto."),
    ("Modpack Hardcore Horror", "Atmosfera tesa, nebbia dinamica, audio spaziale e risorse scarse."),
    ("Modpack Tech-Lite", "Automazione essenziale, treni e logistica senza centinaia di ricette dispersive."),
]

_HOOKS = [
    "Ogni bioma ha un evento unico settimanale con ricompense rare.",
    "Avvio in meno di 15 secondi anche su PC portatili con 4 GB di RAM.",
    "Progettato per serie YouTube/TikTok con progressione visiva immediata.",
    "Perfetto per server SMP tra amici: zero lag TPS e bilanciamento pulito.",
    "Include un libro guida interattivo in italiano e inglese fin dal primo spawn.",
    "Struttura modulare: aggiungi o rimuovi shader e QoL senza rompere i salvataggi.",
    "Sfida a stagioni con meteo dinamico che cambia mob, colture e loot.",
    "Combat fluido, parate reattive e boss telegraphed stile souls-lite.",
]

_LOADERS = ["fabric", "neoforge", "forge", "datapack"]
_PLATFORMS = ["modrinth", "curseforge"]


class IdeaGenerator:
    """Genera idee basate sui progetti reali e suggerimenti sempre nuovi di pack."""

    def generate(self, analysis: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Idee mirate derivate esclusivamente dai progetti reali collegati."""
        projects: List[Dict[str, Any]] = list(analysis.get("projects") or [])
        if not projects:
            return []

        top_projects: List[Dict[str, Any]] = list(analysis.get("top_performers") or [])
        potential: List[Dict[str, Any]] = list(analysis.get("potential_projects") or [])
        target_mc = str((analysis.get("summary") or {}).get("target_mc_version") or "1.21.4")

        category_counter: Counter[str] = Counter()
        loader_counter: Counter[str] = Counter()
        for p in top_projects:
            for c in p.get("categories") or []:
                category_counter[c] += 1
            for l in p.get("loaders") or []:
                loader_counter[l] += 1

        top_cat = category_counter.most_common(1)[0][0] if category_counter else "utility"
        top_loader = loader_counter.most_common(1)[0][0] if loader_counter else "fabric"
        best_title = top_projects[0]["title"]
        best_potential = potential[0]["title"] if potential else None

        ideas: List[Dict[str, Any]] = [
            {
                "id": "idea-opt-pack",
                "platform": "modrinth" if top_projects[0]["platform"] == "both" else top_projects[0]["platform"],
                "kind": "Add-on / Espansione",
                "title": f"Companion {top_cat.capitalize()} per {best_title}",
                "score": 94,
                "effort": "Medio",
                "trend_label": "Basato sul tuo Top Performer",
                "rationale": f"Il tuo progetto migliore ('{best_title}') guida le metriche nel filone '{top_cat}'. Un add-on o edizione aggiornata puo' convertire subito il tuo pubblico esistente.",
                "tags": [top_cat, top_loader, target_mc],
            }
        ]

        outdated = [
            p for p in projects
            if p.get("platform") in {"modrinth", "curseforge", "both"}
            and any(iss.get("code") == "outdated_version" for iss in (p.get("audit_issues") or []))
        ]
        if outdated:
            first_old = outdated[0]
            ideas.append({
                "id": f"idea-update-{first_old['id']}",
                "platform": "modrinth" if first_old["platform"] == "both" else first_old["platform"],
                "kind": f"Update {target_mc}",
                "title": f"Aggiorna {first_old['title']} a Minecraft {target_mc}",
                "score": 92,
                "effort": "Medio-Basso",
                "trend_label": "Gap versione rilevato",
                "rationale": f"{len(outdated)} dei tuoi progetti non risultano ancora pubblicati per {target_mc}. Aggiornarli riattiva subito download e ricerca.",
                "tags": [target_mc, "update", first_old["platform"]],
            })

        if best_potential:
            ideas.append({
                "id": "idea-boost-potential",
                "platform": "modrinth" if potential[0]["platform"] == "both" else potential[0]["platform"],
                "kind": "Rilancio Visibilita'",
                "title": f"Showcase & Release 2.0 per {best_potential}",
                "score": 90,
                "effort": "Basso",
                "trend_label": "Alto engagement",
                "rationale": f"'{best_potential}' ha un engagement ratio superiore alla media rispetto alla visibilita': migliorare titolo SEO, cover/GIF e descrizione puo' spingerne i risultati.",
                "tags": ["seo", "showcase", "high-ratio", target_mc],
            })

        present_platforms = set()
        for p in projects:
            for plat in (p.get("platforms") or [p.get("platform")]):
                if plat and plat != "both":
                    present_platforms.add(plat)

        if "modrinth" in present_platforms and "curseforge" not in present_platforms:
            ideas.append({
                "id": "idea-crosspublish-cf",
                "platform": "curseforge",
                "kind": "Cross-Publish",
                "title": "Pubblica i tuoi progetti Modrinth anche su CurseForge",
                "score": 88,
                "effort": "Basso",
                "trend_label": "Espansione pubblico",
                "rationale": "Hai gia' progetti attivi su Modrinth ma nessuno su CurseForge: il cross-publish porta nuovo traffico senza scrivere codice extra.",
                "tags": ["cross-platform", "curseforge", "growth"],
            })
        elif "curseforge" in present_platforms and "modrinth" not in present_platforms:
            ideas.append({
                "id": "idea-crosspublish-mr",
                "platform": "modrinth",
                "kind": "Cross-Publish",
                "title": "Pubblica i tuoi progetti CurseForge anche su Modrinth",
                "score": 88,
                "effort": "Basso",
                "trend_label": "Espansione pubblico",
                "rationale": "Hai progetti su CurseForge ma nessuno su Modrinth: distribuirli su entrambe le piattaforme raddoppia l'audience potenziale.",
                "tags": ["cross-platform", "modrinth", "growth"],
            })

        if "modrinth" in present_platforms or "curseforge" in present_platforms:
            ideas.append({
                "id": "idea-fiverr-service",
                "platform": "fiverr",
                "kind": "Servizio su misura",
                "title": f"Offri porting & fix crash {top_loader.capitalize()} ({target_mc})",
                "score": 86,
                "effort": "Basso",
                "trend_label": "Monetizzazione diretta",
                "rationale": f"Puoi valorizzare l'esperienza reale dimostrata con '{best_title}' proponendo porting e ottimizzazioni su Fiverr.",
                "tags": ["fiverr", top_loader, "porting", target_mc],
            })

        ideas.sort(key=lambda i: i["score"], reverse=True)
        return ideas

    def generate_pack_ideas(self, analysis: Dict[str, Any] | None = None, count: int = 3) -> List[Dict[str, Any]]:
        """Genera sempre nuovi concept accattivanti di pack ad ogni chiamata."""
        rng = random.SystemRandom()
        summary = (analysis or {}).get("summary") or {}
        projects = (analysis or {}).get("projects") or []
        target_mc = str(summary.get("target_mc_version") or "1.21.4")

        # Se l'utente ha progetti reali, pesca i suoi loader/categorie preferiti per dare piu' coerenza
        user_loaders = sorted({
            l for p in projects for l in (p.get("loaders") or []) if l in {"fabric", "neoforge", "forge", "quilt", "datapack"}
        })
        user_cats = sorted({c for p in projects for c in (p.get("categories") or []) if c})

        prefixes = rng.sample(_PACK_PREFIXES, k=min(count, len(_PACK_PREFIXES)))
        subjects = rng.sample(_PACK_SUBJECTS, k=min(count, len(_PACK_SUBJECTS)))
        types = rng.sample(_PACK_TYPES, k=min(count, len(_PACK_TYPES)))
        hooks = rng.sample(_HOOKS, k=min(count, len(_HOOKS)))

        packs: List[Dict[str, Any]] = []
        for idx in range(count):
            kind, base_desc = types[idx]
            name = f"{prefixes[idx]} {subjects[idx]}"
            hook = hooks[idx]

            if "Datapack" in kind:
                loader = "datapack"
            elif "Resource" in kind:
                loader = "minecraft"
            elif user_loaders and rng.random() < 0.7:
                loader = rng.choice(user_loaders)
            else:
                loader = rng.choice(_LOADERS)

            platform = rng.choice(_PLATFORMS)
            extra_tag = rng.choice(user_cats) if user_cats else rng.choice(["smp", "vanilla-plus", "performance", "exploration", "cozy"])
            score = rng.randint(84, 98)

            packs.append({
                "id": f"pack-{uuid.uuid4().hex[:8]}",
                "platform": platform,
                "kind": kind,
                "title": name,
                "tagline": hook,
                "rationale": f"{base_desc} {hook}",
                "loader": loader,
                "mc_version": target_mc,
                "score": score,
                "effort": rng.choice(["Basso", "Medio-Basso", "Medio"]),
                "trend_label": rng.choice(["Alto potenziale virale", "Trend 2026", "Nicchia scoperta", "Richiesta SMP"]),
                "tags": sorted({loader, extra_tag, target_mc, kind.split()[0].lower()}),
            })

        packs.sort(key=lambda p: p["score"], reverse=True)
        return packs
