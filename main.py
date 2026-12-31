import base64
import hashlib
import json
import os
import secrets
from typing import Any, Dict, Optional

import requests
from fastapi import HTTPException, Request, Response
from pydantic import BaseModel

# --- Sessioni isolate in memoria (zero dati condivisi tra utenti) ---
_SESSIONS: Dict[str, Dict[str, Any]] = {}
SESSION_COOKIE_NAME = "modgest_session"


def _empty_session() -> Dict[str, Any]:
    return {
        "settings": {},          # modrinth_username, curseforge_api_key, telegram_chat_id, ecc.
        "dashboard": None,       # cache dashboard solo di questa sessione
        "events": [],
        "saved_ideas": [],
        "fiverr_gigs": [],
        "telegram_logs": [],
    }


def get_session(request: Request, response: Response) -> Dict[str, Any]:
    sid = request.cookies.get(SESSION_COOKIE_NAME)
    if not sid or sid not in _SESSIONS:
        sid = secrets.token_urlsafe(32)
        _SESSIONS[sid] = _empty_session()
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
            max_age=60 * 60 * 24 * 7,  # 7 giorni (finché il server resta attivo)
        )
    return _SESSIONS[sid]


# --- Cifratura leggera (PBKDF2 + XOR stream cifrato con HMAC) senza dipendenze extra ---
def _derive_key_and_mac(passphrase: str, salt: bytes) -> tuple[bytes, bytes]:
    material = hashlib.pbkdf2_hmac("sha256", passphrase.encode("utf-8"), salt, 150_000, dklen=64)
    return material[:32], material[32:]


def _keystream(key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        block = hashlib.sha256(key + nonce + counter.to_bytes(4, "big")).digest()
        out.extend(block)
        counter += 1
    return bytes(out[:length])


def encrypt_payload(data: Dict[str, Any], passphrase: str) -> Dict[str, str]:
    raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
    salt = os.urandom(16)
    nonce = os.urandom(16)
    enc_key, mac_key = _derive_key_and_mac(passphrase, salt)
    ks = _keystream(enc_key, nonce, len(raw))
    cipher = bytes(a ^ b for a, b in zip(raw, ks))
    import hmac
    tag = hmac.new(mac_key, salt + nonce + cipher, hashlib.sha256).hexdigest()
    return {
        "v": "1",
        "salt": base64.b64encode(salt).decode("ascii"),
        "nonce": base64.b64encode(nonce).decode("ascii"),
        "cipher": base64.b64encode(cipher).decode("ascii"),
        "tag": tag,
    }


def decrypt_payload(envelope: Dict[str, str], passphrase: str) -> Dict[str, Any]:
    import hmac
    salt = base64.b64decode(envelope["salt"])
    nonce = base64.b64decode(envelope["nonce"])
    cipher = base64.b64decode(envelope["cipher"])
    enc_key, mac_key = _derive_key_and_mac(passphrase, salt)
    expected_tag = hmac.new(mac_key, salt + nonce + cipher, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_tag, envelope.get("tag", "")):
        raise ValueError("Passphrase errata o file backup corrotto.")
    ks = _keystream(enc_key, nonce, len(cipher))
    raw = bytes(a ^ b for a, b in zip(cipher, ks))
    return json.loads(raw.decode("utf-8"))


# --- Payload API ---
class TelegramBackupPayload(BaseModel):
    chat_id: str
    passphrase: str
    bot_token: Optional[str] = None  # opzionale: se vuoto usa TELEGRAM_BOT_TOKEN dell'env


class TelegramRestorePayload(BaseModel):
    backup_json: str
    passphrase: str


def _resolve_bot_token(session_settings: Dict[str, Any], override_token: Optional[str]) -> str:
    token = (
        override_token
        or session_settings.get("telegram_bot_token")
        or os.getenv("TELEGRAM_BOT_TOKEN", "")
    ).strip()
    if not token:
        raise HTTPException(status_code=400, detail="Token del bot Telegram non configurato.")
    return token


@app.post("/api/session/backup-telegram")
def api_session_backup_telegram(
    payload: TelegramBackupPayload,
    request: Request,
    response: Response,
) -> Dict[str, Any]:
    sess = get_session(request, response)
    token = _resolve_bot_token(sess["settings"], payload.bot_token)

    snapshot = {
        "settings": sess["settings"],
        "saved_ideas": sess["saved_ideas"],
        "fiverr_gigs": sess["fiverr_gigs"],
    }
    encrypted = encrypt_payload(snapshot, payload.passphrase)
    doc_bytes = json.dumps(encrypted, indent=2).encode("utf-8")

    url = f"https://api.telegram.org/bot{token}/sendDocument"
    resp = requests.post(
        url,
        data={
            "chat_id": payload.chat_id.strip(),
            "caption": "ModGest backup sessione (cifrato). Per ripristinarlo, incolla il file nella UI.",
        },
        files={"document": ("modgest_backup.json", doc_bytes, "application/json")},
        timeout=20,
    )
    if not resp.ok:
        raise HTTPException(status_code=502, detail=f"Errore Telegram API: {resp.text}")

    return {"ok": True, "message": "Backup cifrato inviato su Telegram."}


@app.post("/api/session/restore-telegram")
def api_session_restore_telegram(
    payload: TelegramRestorePayload,
    request: Request,
    response: Response,
) -> Dict[str, Any]:
    sess = get_session(request, response)
    try:
        envelope = json.loads(payload.backup_json)
        snapshot = decrypt_payload(envelope, payload.passphrase)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Ripristino fallito: {exc}") from exc

    sess["settings"] = snapshot.get("settings") or {}
    sess["saved_ideas"] = snapshot.get("saved_ideas") or []
    sess["fiverr_gigs"] = snapshot.get("fiverr_gigs") or []
    sess["dashboard"] = None
    return {"ok": True, "message": "Sessione ripristinata dal backup Telegram."}
