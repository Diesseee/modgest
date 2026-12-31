import secrets
from fastapi import Request, Response

_SESSIONS: Dict[str, Dict[str, Any]] = {}
SESSION_COOKIE_NAME = "modgest_session"


def _empty_settings():
    # Parte sempre da una configurazione vuota senza leggere file locali
    return merge_settings_update(load_settings().model_copy(update={
        "modrinth_username": "",
        "modrinth_api_key": "",
        "curseforge_api_key": "",
        "fiverr_api_endpoint": "",
        "fiverr_api_key": "",
        "fiverr_imap_user": "",
        "fiverr_imap_password": "",
        "fiverr_webhook_secret": "",
        "telegram_bot_token": "",
        "telegram_chat_id": "",
    }), {})


def get_session(request: Request, response: Response) -> Dict[str, Any]:
    sid = request.cookies.get(SESSION_COOKIE_NAME)
    if not sid or sid not in _SESSIONS:
        sid = secrets.token_urlsafe(32)
        _SESSIONS[sid] = {
            "settings": _empty_settings(),
            "dashboard": None,
            "events": [],
            "saved_ideas": [],
            "telegram_logs": [],
        }
        is_https = request.headers.get("x-forwarded-proto") == "https"
        response.set_cookie(
            key=SESSION_COOKIE_NAME,
            value=sid,
            httponly=True,
            samesite="lax",
            secure=is_https,
        )
    return _SESSIONS[sid]


def _build_services(sess: Dict[str, Any]):
    settings = sess["settings"]
    modrinth = ModrinthClient(settings)
    curseforge = CurseForgeClient(settings)
    fiverr = FiverrClient(settings, storage)
    telegram = TelegramBridge(settings, storage)
    analyzer = ProjectAnalyzer(target_mc_version=settings.target_mc_version)
    idea_gen = IdeaGenerator()
    return settings, modrinth, curseforge, fiverr, telegram, analyzer, idea_gen
