"""ModGest — Entry point locale (FastAPI + UI moderna desktop/web).

Avvio rapido:
    pip install -r requirements.txt
    python main.py
"""

from __future__ import annotations

import argparse
import os
import secrets
import sys
import threading
import time
import webbrowser
from copy import deepcopy
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

try:
    import uvicorn
    from fastapi import FastAPI, Header, HTTPException, Request, Response
    from fastapi.responses import FileResponse
    from fastapi.staticfiles import StaticFiles
    from pydantic import BaseModel
except ImportError as exc:  # pragma: no cover
    print(
        f"[ModGest] Dipendenza mancante: {exc.name}\n"
        "Installa le dipendenze con:\n"
        "    pip install -r requirements.txt",
        file=sys.stderr,
    )
    sys.exit(1)

from api.base import ConnectorResult, InboxEvent, ProjectItem
from api.curseforge_client import CurseForgeClient
from api.fiverr_client import FiverrClient
from api.modrinth_client import ModrinthClient
from config.settings import APP_NAME, load_settings, merge_settings_update, save_settings
from core.analyzer import ProjectAnalyzer
from core.deduplicator import merge_duplicate_projects
from core.idea_generator import IdeaGenerator
from core.storage import LocalStorage
from core.telegram_bridge import TelegramBridge

UI_DIR = BASE_DIR / "ui"

app = FastAPI(title=f"{APP_NAME} API", version="1.2.0")
app.mount("/static", StaticFiles(directory=str(UI_DIR)), name="static")

storage = LocalStorage()
_state_lock = threading.Lock()
_cached_dashboard: Optional[Dict[str, Any]] = None

_SESSIONS: Dict[str, Dict[str, Any]] = {}
SESSION_COOKIE_NAME = "modgest_session"
_SESSION_MOD_KEYS = (
    "modrinth_username",
    "modrinth_api_key",
    "curseforge_api_key",
    "curseforge_game_id",
)


def _empty_mod_session() -> Dict[str, Any]:
    return {
        "modrinth_username": "",
        "modrinth_api_key": "",
        "curseforge_api_key": "",
        "curseforge_game_id": None,
        "dashboard": None,
        "events": [],
        "saved_ideas": [],
        "telegram_logs": [],
    }


def get_session(request: Request, response: Response) -> Dict[str, Any]:
    sid = request.cookies.get(SESSION_COOKIE_NAME)
    with _state_lock:
        if not sid or sid not in _SESSIONS:
            sid = secrets.token_urlsafe(32)
            _SESSIONS[sid] = _empty_mod_session()
            is_https = (
                request.headers.get("x-forwarded-proto") == "https"
                or os.getenv("SESSION_COOKIE_SECURE", "").lower() == "true"
            )
            response.set_cookie(
                key=SESSION_COOKIE_NAME,
                value=sid,
                httponly=True,
                samesite="lax",
                secure=is_https,
                max_age=60 * 60 * 24 * 7,
            )
        return _SESSIONS[sid]


def _clean_api_secret(value: Any, current: str = "") -> str:
    if not isinstance(value, str):
        return current
    cleaned = value.strip()
    if not cleaned:
        return current
    if "•" in cleaned or "…" in cleaned:
        return current
    try:
        cleaned.encode("latin-1")
    except UnicodeEncodeError as exc:
        raise HTTPException(
            status_code=400,
            detail="La chiave API contiene caratteri non validi (non Latin-1).",
        ) from exc
    return cleaned


def _effective_settings(session: Optional[Dict[str, Any]] = None):
    """Restituisce le impostazioni unendo Telegram da config/settings e Modrinth/CurseForge da sessione."""
    base = deepcopy(load_settings())
    for attr in ("modrinth_username", "modrinth_api_key", "curseforge_api_key"):
        if hasattr(base, attr):
            setattr(base, attr, "")
    if session:
        if session.get("modrinth_username") is not None and hasattr(base, "modrinth_username"):
            base.modrinth_username = session["modrinth_username"]
        if session.get("modrinth_api_key") is not None and hasattr(base, "modrinth_api_key"):
            base.modrinth_api_key = session["modrinth_api_key"]
        if session.get("curseforge_api_key") is not None and hasattr(base, "curseforge_api_key"):
            base.curseforge_api_key = session["curseforge_api_key"]
        if session.get("curseforge_game_id") is not None and hasattr(base, "curseforge_game_id"):
            base.curseforge_game_id = session["curseforge_game_id"]
    return base


def _extract_session_mod_updates(payload: Dict[str, Any]) -> Dict[str, Any]:
    return {key: payload[key] for key in _SESSION_MOD_KEYS if key in payload}


def _strip_mod_keys_from_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in payload.items() if k not in _SESSION_MOD_KEYS}


class CsvImportPayload(BaseModel):
    csv_content: str


class ForwardPayload(BaseModel):
    source: str = "system"
    title: str
    body: str
    url: str = ""


class GigPayload(BaseModel):
    id: Optional[str] = None
    title: str
    summary: str = ""
    url: str = "https://www.fiverr.com/"
    views: int = 0
    saves: int = 0
    orders: int = 0
    active_orders: int = 0
    price_usd: float = 0.0
    delivery_days: int = 5
    rating: float = 0.0
    reviews_count: int = 0
    categories: List[str] = ["fiverr"]


def _build_services(session: Optional[Dict[str, Any]] = None):
    settings = _effective_settings(session)
    modrinth = ModrinthClient(settings)
    curseforge = CurseForgeClient(settings)
    fiverr = FiverrClient(settings, storage)
    telegram = TelegramBridge(settings, storage)
    analyzer = ProjectAnalyzer(target_mc_version=settings.target_mc_version)
    idea_gen = IdeaGenerator()
    return settings, modrinth, curseforge, fiverr, telegram, analyzer, idea_gen


def _preset_telegram_status(settings) -> Dict[str, Any]:
    return {
        "ok": bool(settings.telegram_bot_token and settings.telegram_chat_id),
        "mode": "live",
        "message": "Bot Telegram preimpostato e attivo in ModGest.",
    }


def _has_any_connection(settings, session: Optional[Dict[str, Any]] = None) -> bool:
    sess = session or {}
    return any([
        sess.get("modrinth_username"),
        sess.get("modrinth_api_key"),
        sess.get("curseforge_api_key"),
        settings.fiverr_api_endpoint,
        settings.fiverr_api_key,
        settings.fiverr_imap_user and settings.fiverr_imap_password,
        settings.fiverr_webhook_secret,
        storage.load_fiverr_gigs(),
    ])


def run_full_sync(notify_new_events: bool = True, session: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Interroga le API reali, deduplica i progetti e aggiorna metriche e messaggi."""
    global _cached_dashboard
    settings, modrinth, curseforge, fiverr, telegram, analyzer, idea_gen = _build_services(session)

    results: List[ConnectorResult] = [
        modrinth.fetch(),
        curseforge.fetch(),
        fiverr.fetch(),
    ]

    raw_items: List[ProjectItem] = []
    all_events: List[InboxEvent] = []
    connectors_status: Dict[str, Dict[str, Any]] = {}

    for res in results:
        connectors_status[res.platform] = res.to_status_dict()
        raw_items.extend(res.items)
        all_events.extend(res.events)

    deduped_items = merge_duplicate_projects(raw_items)
    analysis = analyzer.analyze(deduped_items)
    ideas = idea_gen.generate(analysis)
    pack_ideas = idea_gen.generate_pack_ideas(analysis, count=3)
    last_scan_at = storage.set_last_scan_at() if _has_any_connection(settings, session) else ""

    stored_events = storage.get_inbox_events(limit=50)
    merged_by_id = {e.get("id"): e for e in stored_events if e.get("id")}
    for ev in all_events:
        ev_dict = ev.to_dict()
        is_new = storage.mark_event_seen(ev.id)
        merged_by_id[ev.id] = ev_dict
        if (
            notify_new_events
            and settings.auto_notify_new_events
            and telegram.is_configured
            and is_new
            and ev.source in {"live", "imap", "webhook", "api"}
        ):
            telegram.forward_notification(ev.platform, ev.title, ev.body, ev.url)

    merged_events = sorted(
        merged_by_id.values(),
        key=lambda e: str(e.get("created_at") or ""),
        reverse=True,
    )[:50]
    storage.save_inbox_events(merged_events)

    dashboard = {
        "app_name": APP_NAME,
        "last_scan_at": last_scan_at,
        "connectors": connectors_status,
        "analysis": analysis,
        "ideas": ideas,
        "pack_ideas": pack_ideas,
        "saved_ideas": storage.get_saved_ideas(),
        "events": merged_events,
        "fiverr_messages": [e for e in merged_events if e.get("platform") == "fiverr"],
        "telegram": {
            "status": _preset_telegram_status(settings),
            "logs": storage.get_telegram_logs(limit=80),
        },
    }

    with _state_lock:
        if session is not None:
            session["dashboard"] = dashboard
        else:
            _cached_dashboard = dashboard
    return dashboard


def get_dashboard(session: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    with _state_lock:
        cached = session.get("dashboard") if session is not None else _cached_dashboard
    if cached is None:
        return run_full_sync(notify_new_events=False, session=session)

    settings = _effective_settings(session)
    events = storage.get_inbox_events(limit=50)
    cached["saved_ideas"] = storage.get_saved_ideas()
    cached["events"] = events
    cached["fiverr_messages"] = [e for e in events if e.get("platform") == "fiverr"]
    cached["telegram"] = {
        "status": _preset_telegram_status(settings),
        "logs": storage.get_telegram_logs(limit=80),
    }
    return cached


# --- Routes UI ---
@app.get("/")
def serve_index() -> FileResponse:
    return FileResponse(str(UI_DIR / "index.html"))


# --- Routes Dashboard & Sync ---
@app.get("/api/health")
def api_health() -> Dict[str, str]:
    return {"status": "ok", "app": APP_NAME}


@app.get("/api/dashboard")
def api_dashboard(request: Request, response: Response) -> Dict[str, Any]:
    session = get_session(request, response)
    return get_dashboard(session)


@app.post("/api/sync")
def api_sync(request: Request, response: Response) -> Dict[str, Any]:
    session = get_session(request, response)
    return run_full_sync(notify_new_events=True, session=session)


# --- Route: Rigenera idee di nuovi pack accattivanti ---
@app.post("/api/ideas/packs/refresh")
def api_refresh_pack_ideas(request: Request, response: Response) -> Dict[str, Any]:
    session = get_session(request, response)
    _, _, _, _, _, _, idea_gen = _build_services(session)
    dash = get_dashboard(session)
    packs = idea_gen.generate_pack_ideas(dash.get("analysis"), count=3)
    with _state_lock:
        if session.get("dashboard") is not None:
            session["dashboard"]["pack_ideas"] = packs
    return {"ok": True, "pack_ideas": packs}


# --- Routes Settings ---
@app.get("/api/settings")
def api_get_settings(request: Request, response: Response) -> Dict[str, Any]:
    session = get_session(request, response)
    settings = _effective_settings(session)
    return {
        "settings": settings.to_masked_dict(),
        "presence": settings.presence_flags(),
    }


@app.post("/api/settings/save-and-test")
def api_save_and_test(
    payload: Dict[str, Any],
    request: Request,
    response: Response,
) -> Dict[str, Any]:
    session = get_session(request, response)
    mod_updates = _extract_session_mod_updates(payload)

    with _state_lock:
        if "modrinth_username" in mod_updates:
            val = mod_updates["modrinth_username"]
            if isinstance(val, str) and val.strip():
                session["modrinth_username"] = val.strip()
        if "modrinth_api_key" in mod_updates:
            session["modrinth_api_key"] = _clean_api_secret(
                mod_updates["modrinth_api_key"],
                session.get("modrinth_api_key", ""),
            )
        if "curseforge_api_key" in mod_updates:
            session["curseforge_api_key"] = _clean_api_secret(
                mod_updates["curseforge_api_key"],
                session.get("curseforge_api_key", ""),
            )
        if "curseforge_game_id" in mod_updates and mod_updates["curseforge_game_id"] is not None:
            session["curseforge_game_id"] = mod_updates["curseforge_game_id"]

    telegram_payload = _strip_mod_keys_from_payload(payload)
    current = load_settings()
    updated = merge_settings_update(current, telegram_payload)
    saved = save_settings(updated)

    effective = _effective_settings(session)
    modrinth = ModrinthClient(effective)
    curseforge = CurseForgeClient(effective)
    fiverr = FiverrClient(effective, storage)
    telegram = TelegramBridge(saved, storage)

    tests = {
        "modrinth": modrinth.test_connection(),
        "curseforge": curseforge.test_connection(),
        "fiverr": fiverr.test_connection(),
        "telegram": telegram.test_connection(),
    }

    run_full_sync(notify_new_events=False, session=session)

    return {
        "ok": True,
        "settings": effective.to_masked_dict(),
        "presence": effective.presence_flags(),
        "tests": tests,
    }


# --- Routes Telegram ---
@app.post("/api/telegram/test")
def api_telegram_test(request: Request, response: Response) -> Dict[str, Any]:
    session = get_session(request, response)
    _, _, _, _, telegram, _, _ = _build_services(session)
    return telegram.send_test_message()


@app.post("/api/telegram/report")
def api_telegram_report(request: Request, response: Response) -> Dict[str, Any]:
    session = get_session(request, response)
    _, _, _, _, telegram, _, _ = _build_services(session)
    dash = get_dashboard(session)
    return telegram.send_status_report(dash["analysis"])


@app.post("/api/telegram/forward")
def api_telegram_forward(
    payload: ForwardPayload,
    request: Request,
    response: Response,
) -> Dict[str, Any]:
    session = get_session(request, response)
    _, _, _, _, telegram, _, _ = _build_services(session)
    return telegram.forward_notification(payload.source, payload.title, payload.body, payload.url)


@app.delete("/api/telegram/logs")
def api_clear_telegram_logs() -> Dict[str, Any]:
    storage.clear_telegram_logs()
    return {"ok": True}


# --- Routes Fiverr ---
@app.post("/api/fiverr/gigs")
def api_add_fiverr_gig(
    payload: GigPayload,
    request: Request,
    response: Response,
) -> Dict[str, Any]:
    session = get_session(request, response)
    _, _, _, fiverr, _, _, _ = _build_services(session)
    item = fiverr.add_manual_gig(payload.model_dump())
    run_full_sync(notify_new_events=False, session=session)
    return {"ok": True, "gig": item.to_dict()}


@app.delete("/api/fiverr/gigs/{gig_id}")
def api_delete_fiverr_gig(
    gig_id: str,
    request: Request,
    response: Response,
) -> Dict[str, Any]:
    session = get_session(request, response)
    _, _, _, fiverr, _, _, _ = _build_services(session)
    deleted = fiverr.delete_manual_gig(gig_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Gig locale non trovato.")
    run_full_sync(notify_new_events=False, session=session)
    return {"ok": True}


@app.post("/api/fiverr/import-csv")
def api_import_fiverr_csv(
    payload: CsvImportPayload,
    request: Request,
    response: Response,
) -> Dict[str, Any]:
    session = get_session(request, response)
    _, _, _, fiverr, _, _, _ = _build_services(session)
    res = fiverr.import_csv(payload.csv_content)
    if res.get("ok"):
        run_full_sync(notify_new_events=False, session=session)
    return res


@app.post("/api/fiverr/poll-messages")
def api_poll_fiverr_messages(request: Request, response: Response) -> Dict[str, Any]:
    session = get_session(request, response)
    settings, _, _, fiverr, telegram, _, _ = _build_services(session)
    events: List[InboxEvent] = []
    notes: List[str] = []
    ok_any = False

    if settings.fiverr_api_endpoint:
        _items, api_ev, api_note, api_ok = fiverr._fetch_custom_api()
        events.extend(api_ev)
        notes.append(api_note)
        ok_any = ok_any or api_ok

    if settings.fiverr_imap_user and settings.fiverr_imap_password:
        imap_ev, imap_note = fiverr.poll_imap_notifications(limit=20, mark_seen=False)
        events.extend(imap_ev)
        notes.append(imap_note)
        ok_any = ok_any or ("Errore IMAP" not in imap_note)

    if not notes:
        return {
            "ok": False,
            "events_found": 0,
            "forwarded": 0,
            "message": "Configura Endpoint API Fiverr oppure Email IMAP Fiverr in Impostazioni.",
        }

    existing = storage.get_inbox_events(limit=50)
    by_id = {e.get("id"): e for e in existing if e.get("id")}
    forwarded = 0
    for ev in events:
        by_id[ev.id] = ev.to_dict()
        if settings.auto_notify_new_events and telegram.is_configured and storage.mark_event_seen(ev.id):
            telegram.forward_notification("fiverr", ev.title, ev.body, ev.url)
            forwarded += 1
    storage.save_inbox_events(
        sorted(by_id.values(), key=lambda e: str(e.get("created_at") or ""), reverse=True)
    )
    return {
        "ok": ok_any,
        "events_found": len(events),
        "forwarded": forwarded,
        "message": " | ".join(notes),
    }


@app.post("/api/webhooks/fiverr")
def api_webhook_fiverr(
    payload: Dict[str, Any],
    request: Request,
    response: Response,
    x_webhook_secret: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    session = get_session(request, response)
    settings, _, _, fiverr, telegram, _, _ = _build_services(session)
    if settings.fiverr_webhook_secret and x_webhook_secret != settings.fiverr_webhook_secret:
        raise HTTPException(status_code=403, detail="Webhook secret non valido.")

    ev = fiverr.parse_webhook_event(payload, source="webhook")
    existing = storage.get_inbox_events(limit=50)
    existing.insert(0, ev.to_dict())
    storage.save_inbox_events(existing)

    tg_res = telegram.forward_notification("fiverr", ev.title, ev.body, ev.url) if telegram.is_configured else None
    return {"ok": True, "event": ev.to_dict(), "telegram": tg_res}


# --- Routes Idee Salvate ---
@app.post("/api/ideas/save")
def api_save_idea(payload: Dict[str, Any]) -> Dict[str, Any]:
    if not payload.get("id") or not payload.get("title"):
        raise HTTPException(status_code=400, detail="Idea non valida.")
    saved = storage.save_idea(payload)
    return {"ok": True, "idea": saved}


@app.delete("/api/ideas/{idea_id}")
def api_delete_idea(idea_id: str) -> Dict[str, Any]:
    deleted = storage.delete_idea(idea_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Idea salvata non trovata.")
    return {"ok": True}


def _open_browser_later(url: str, delay: float = 0.9) -> None:
    def _worker() -> None:
        time.sleep(delay)
        try:
            webbrowser.open(url)
        except Exception:
            pass

    threading.Thread(target=_worker, daemon=True).start()


def main() -> None:
    parser = argparse.ArgumentParser(description=f"Avvia {APP_NAME} in locale.")
    parser.add_argument("--host", default=os.getenv("APP_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("APP_PORT", "8765")))
    parser.add_argument("--no-browser", action="store_true", help="Non aprire automaticamente il browser.")
    parser.add_argument("--desktop", action="store_true", help="Prova ad aprire in finestra nativa con pywebview.")
    args = parser.parse_args()

    url = f"http://{args.host}:{args.port}"
    print(f"🚀 {APP_NAME} avviato su {url}")
    print("   Premi Ctrl+C per arrestare il server.")

    if args.desktop:
        try:
            import webview  # type: ignore

            srv_thread = threading.Thread(
                target=uvicorn.run,
                args=(app,),
                kwargs={"host": args.host, "port": args.port, "log_level": "warning"},
                daemon=True,
            )
            srv_thread.start()
            time.sleep(0.8)
            webview.create_window(APP_NAME, url, width=1360, height=860, min_size=(960, 640))
            webview.start()
            return
        except ImportError:
            print("   (pywebview non installato: apro nel browser predefinito)")

    if not args.no_browser:
        _open_browser_later(url)

    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
