"""Connettore reale e modulare per Fiverr (zero dati demo, zero scraping rischioso).

Poiche' Fiverr non fornisce una API pubblica aperta per leggere la chat privata,
questo modulo accetta unicamente sorgenti reali configurate dall'utente:
1. API Endpoint custom + API Key/Token (es. bridge personale): legge gig e messaggi
2. IMAP SSL sulle email ufficiali di notifica inviate da fiverr.com: legge i nuovi messaggi reali
3. Webhook locale (`POST /api/webhooks/fiverr`) da Make/Zapier/n8n/email-forwarding
4. Inserimento manuale o importazione CSV dei propri gig reali
"""

from __future__ import annotations

import csv
import email
import email.utils
import imaplib
import io
import uuid
from datetime import datetime, timezone
from email.header import decode_header
from typing import Any, Dict, List, Tuple

import requests

from config.settings import AppSettings
from core.storage import LocalStorage

from .base import ConnectorResult, InboxEvent, ProjectItem


def _decode_mime(value: str) -> str:
    if not value:
        return ""
    parts = decode_header(value)
    decoded: List[str] = []
    for chunk, encoding in parts:
        if isinstance(chunk, bytes):
            decoded.append(chunk.decode(encoding or "utf-8", errors="replace"))
        else:
            decoded.append(chunk)
    return "".join(decoded).strip()


def _extract_email_body(msg: email.message.Message) -> str:
    if msg.is_multipart():
        for part in msg.walk():
            content_type = part.get_content_type()
            disposition = str(part.get("Content-Disposition") or "")
            if content_type == "text/plain" and "attachment" not in disposition:
                payload = part.get_payload(decode=True)
                if payload:
                    return payload.decode(part.get_content_charset() or "utf-8", errors="replace").strip()
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            return payload.decode(msg.get_content_charset() or "utf-8", errors="replace").strip()
    return ""


class FiverrClient:
    """Gestore reale e modulare per messaggi e gig Fiverr."""

    def __init__(self, settings: AppSettings, storage: LocalStorage) -> None:
        self.settings = settings
        self.storage = storage

    def fetch(self) -> ConnectorResult:
        """Recupera solo dati reali da API custom, IMAP email o archivio manuale/CSV."""
        items: List[ProjectItem] = []
        events: List[InboxEvent] = []
        notes: List[str] = []
        active_modes: List[str] = []
        had_error = False

        # 1. Endpoint API custom (con API Key/Token)
        if self.settings.fiverr_api_endpoint and self.settings.fiverr_mode in {"auto", "api"}:
            api_items, api_events, api_note, api_ok = self._fetch_custom_api()
            notes.append(api_note)
            if api_ok:
                items.extend(api_items)
                events.extend(api_events)
                active_modes.append("live")
            else:
                had_error = True

        # 2. Email IMAP ufficiali Fiverr (messaggi reali in ingresso)
        if self.settings.fiverr_imap_user and self.settings.fiverr_imap_password and self.settings.fiverr_mode in {"auto", "imap"}:
            imap_events, imap_note = self.poll_imap_notifications(limit=20, mark_seen=False)
            notes.append(imap_note)
            if "Errore IMAP" in imap_note:
                had_error = True
            else:
                events.extend(imap_events)
                active_modes.append("imap")

        # 3. Gig inseriti manualmente o importati da CSV dall'utente
        stored_gigs = self.storage.load_fiverr_gigs()
        if stored_gigs and not items:
            items = [ProjectItem(**g) for g in stored_gigs]
            active_modes.append("manual")

        if active_modes:
            primary_mode = active_modes[0]
            return ConnectorResult(
                platform="fiverr",
                mode=primary_mode,
                ok=True,
                message=" | ".join(notes) if notes else f"Fiverr attivo ({len(items)} gig, {len(events)} messaggi).",
                items=items,
                events=events,
            )

        if had_error:
            return ConnectorResult(
                platform="fiverr",
                mode="error",
                ok=False,
                message=" | ".join(notes),
                items=[],
                events=[],
            )

        if self.settings.fiverr_webhook_secret or self.settings.fiverr_mode == "webhook":
            return ConnectorResult(
                platform="fiverr",
                mode="webhook",
                ok=True,
                message="Webhook Fiverr pronto su POST /api/webhooks/fiverr (in attesa di messaggi reali).",
                items=[],
                events=[],
            )

        if self.settings.fiverr_api_key and not self.settings.fiverr_api_endpoint:
            return ConnectorResult(
                platform="fiverr",
                mode="partial",
                ok=False,
                message="Token Fiverr salvato: inserisci anche l'Endpoint API (o collega Email IMAP / Webhook) per ricevere i messaggi reali.",
                items=[],
                events=[],
            )

        return ConnectorResult(
            platform="fiverr",
            mode="unconfigured",
            ok=False,
            message="Non collegato. Configura API/Endpoint, Email IMAP Fiverr o Webhook in Impostazioni.",
            items=[],
            events=[],
        )

    def _fetch_custom_api(self) -> Tuple[List[ProjectItem], List[InboxEvent], str, bool]:
        """Interroga un endpoint REST API Fiverr / bridge personale."""
        try:
            headers = {"Accept": "application/json"}
            if self.settings.fiverr_api_key:
                headers["Authorization"] = f"Bearer {self.settings.fiverr_api_key}"
            resp = requests.get(
                self.settings.fiverr_api_endpoint,
                headers=headers,
                timeout=12,
            )
            if resp.status_code != 200:
                return [], [], f"Endpoint Fiverr HTTP {resp.status_code}.", False
            raw = resp.json()
            raw_gigs = raw.get("gigs") if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
            raw_messages = raw.get("messages") or raw.get("events") or [] if isinstance(raw, dict) else []

            items = [self._map_gig_dict(row, source="api") for row in raw_gigs if isinstance(row, dict)]
            events = [self.parse_webhook_event(msg, source="api") for msg in raw_messages if isinstance(msg, dict)]
            return items, events, f"API Fiverr connessa ({len(items)} gig, {len(events)} messaggi).", True
        except Exception as exc:
            return [], [], f"Errore endpoint Fiverr: {exc}", False

    def import_csv(self, csv_content: str) -> Dict[str, Any]:
        """Importa gig Fiverr reali da CSV."""
        reader = csv.DictReader(io.StringIO(csv_content.strip()))
        imported: List[ProjectItem] = []
        now = datetime.now(timezone.utc).isoformat()

        for row in reader:
            norm = {str(k).strip().lower(): (v or "").strip() for k, v in row.items() if k is not None}
            title = norm.get("title") or norm.get("gig") or norm.get("nome") or ""
            if not title:
                continue
            item = ProjectItem(
                id=norm.get("id") or f"fv-csv-{uuid.uuid4().hex[:8]}",
                platform="fiverr",
                title=title,
                item_type="gig",
                summary=norm.get("summary") or norm.get("descrizione") or "",
                description_length=len(norm.get("summary") or norm.get("descrizione") or ""),
                url=norm.get("url") or "https://www.fiverr.com/",
                downloads=int(float(norm.get("impressions") or norm.get("views") or norm.get("visualizzazioni") or 0)),
                followers=int(float(norm.get("saves") or norm.get("favorites") or norm.get("salvataggi") or 0)),
                orders=int(float(norm.get("orders") or norm.get("ordini") or 0)),
                active_orders=int(float(norm.get("active_orders") or norm.get("attivi") or 0)),
                rating=float(norm.get("rating") or 0.0),
                reviews_count=int(float(norm.get("reviews") or norm.get("recensioni") or 0)),
                price_usd=float(norm.get("price") or norm.get("prezzo") or 0.0),
                delivery_days=int(float(norm.get("delivery_days") or norm.get("consegna_giorni") or 5)),
                response_rate=float(norm.get("response_rate") or 0.0),
                categories=[c.strip() for c in (norm.get("categories") or norm.get("tag") or "fiverr").split(";") if c.strip()],
                published_at=norm.get("published_at") or now,
                updated_at=norm.get("updated_at") or now,
                status=norm.get("status") or "active",
                source="csv",
            )
            imported.append(item)

        if not imported:
            return {"ok": False, "imported": 0, "message": "Nessun gig valido trovato nel CSV."}

        existing = self.storage.load_fiverr_gigs()
        by_title = {g.get("title", "").lower(): g for g in existing}
        for item in imported:
            by_title[item.title.lower()] = item.to_dict()

        self.storage.save_fiverr_gigs(list(by_title.values()))
        return {
            "ok": True,
            "imported": len(imported),
            "message": f"Importati {len(imported)} gig Fiverr dal CSV.",
        }

    def add_manual_gig(self, payload: Dict[str, Any]) -> ProjectItem:
        """Crea o aggiorna un gig Fiverr reale inserito dall'utente."""
        now = datetime.now(timezone.utc).isoformat()
        title = str(payload.get("title") or "").strip()
        if not title:
            raise ValueError("Il titolo del gig e' obbligatorio.")

        summary = str(payload.get("summary") or "").strip()
        item = ProjectItem(
            id=str(payload.get("id") or f"fv-man-{uuid.uuid4().hex[:8]}"),
            platform="fiverr",
            title=title,
            item_type="gig",
            summary=summary,
            description_length=max(len(summary), int(payload.get("description_length") or len(summary))),
            url=str(payload.get("url") or "https://www.fiverr.com/").strip(),
            downloads=max(0, int(payload.get("views") or payload.get("downloads") or 0)),
            followers=max(0, int(payload.get("saves") or payload.get("followers") or 0)),
            orders=max(0, int(payload.get("orders") or 0)),
            active_orders=max(0, int(payload.get("active_orders") or 0)),
            rating=max(0.0, min(5.0, float(payload.get("rating") or 0.0))),
            reviews_count=max(0, int(payload.get("reviews_count") or 0)),
            price_usd=max(0.0, float(payload.get("price_usd") or 0.0)),
            delivery_days=max(1, int(payload.get("delivery_days") or 5)),
            response_rate=max(0.0, min(100.0, float(payload.get("response_rate") or 0.0))),
            categories=[c.strip() for c in (payload.get("categories") or ["fiverr"]) if str(c).strip()],
            published_at=str(payload.get("published_at") or now),
            updated_at=now,
            status="active",
            source="manual",
        )

        existing = [g for g in self.storage.load_fiverr_gigs() if g.get("id") != item.id]
        existing.insert(0, item.to_dict())
        self.storage.save_fiverr_gigs(existing)
        return item

    def delete_manual_gig(self, gig_id: str) -> bool:
        existing = self.storage.load_fiverr_gigs()
        remaining = [g for g in existing if g.get("id") != gig_id]
        if len(remaining) == len(existing):
            return False
        self.storage.save_fiverr_gigs(remaining)
        return True

    def parse_webhook_event(self, payload: Dict[str, Any], source: str = "webhook") -> InboxEvent:
        """Converte un messaggio reale ricevuto da webhook o API bridge in InboxEvent."""
        sender = str(payload.get("sender") or payload.get("from") or "Cliente Fiverr").strip()
        event_type = str(payload.get("event_type") or payload.get("type") or "message").strip().lower()
        title = str(payload.get("title") or payload.get("subject") or f"Messaggio Fiverr da {sender}").strip()
        body = str(payload.get("body") or payload.get("message") or payload.get("text") or "").strip()
        url = str(payload.get("url") or "https://www.fiverr.com/inbox").strip()
        created = str(payload.get("created_at") or "").strip()
        ev_id = str(payload.get("id") or f"fv-{source}-{uuid.uuid4().hex[:8]}")
        kwargs: Dict[str, Any] = {
            "id": ev_id,
            "platform": "fiverr",
            "event_type": event_type,
            "title": title,
            "body": body[:1500] or "(Nessun testo)",
            "sender": sender,
            "url": url,
            "source": source,
        }
        if created:
            kwargs["created_at"] = created
        return InboxEvent(**kwargs)

    def poll_imap_notifications(self, limit: int = 20, mark_seen: bool = False) -> Tuple[List[InboxEvent], str]:
        """Legge via IMAP SSL le email reali provenienti da fiverr.com."""
        if not (self.settings.fiverr_imap_user and self.settings.fiverr_imap_password):
            return [], "Email IMAP Fiverr non configurata."

        events: List[InboxEvent] = []
        sender_filter = self.settings.fiverr_imap_sender_filter or "fiverr.com"
        try:
            mail = imaplib.IMAP4_SSL(self.settings.fiverr_imap_host, self.settings.fiverr_imap_port, timeout=12)
            try:
                mail.login(self.settings.fiverr_imap_user, self.settings.fiverr_imap_password)
                mail.select("INBOX", readonly=not mark_seen)
                # Prima cerca messaggi recenti da fiverr.com (anche gia' letti, cosi' l'utente li vede subito)
                status, data = mail.search(None, f'(FROM "{sender_filter}")')
                if status != "OK":
                    return [], "Ricerca email Fiverr via IMAP non riuscita."
                msg_ids = (data[0] or b"").split()
                for msg_id in reversed(msg_ids[-limit:]):
                    res, raw_parts = mail.fetch(msg_id, "(RFC822)")
                    if res != "OK" or not raw_parts or not raw_parts[0]:
                        continue
                    msg = email.message_from_bytes(raw_parts[0][1])
                    subject = _decode_mime(msg.get("Subject") or "Messaggio Fiverr")
                    sender = _decode_mime(msg.get("From") or "Fiverr")
                    body = _extract_email_body(msg)[:1200]
                    msg_uid = msg.get("Message-ID") or msg_id.decode("ascii", errors="ignore")
                    date_hdr = msg.get("Date") or ""
                    iso_date = datetime.now(timezone.utc).isoformat()
                    if date_hdr:
                        try:
                            dt = email.utils.parsedate_to_datetime(date_hdr)
                            if dt.tzinfo is None:
                                dt = dt.replace(tzinfo=timezone.utc)
                            iso_date = dt.isoformat()
                        except Exception:
                            pass
                    events.append(
                        InboxEvent(
                            id=f"fv-imap-{abs(hash(msg_uid))}",
                            platform="fiverr",
                            event_type="message" if "message" in subject.lower() else "order",
                            title=subject,
                            body=body or "Email Fiverr ricevuta.",
                            sender=sender,
                            url="https://www.fiverr.com/inbox",
                            created_at=iso_date,
                            source="imap",
                        )
                    )
            finally:
                try:
                    mail.logout()
                except Exception:
                    pass
            return events, f"IMAP Fiverr attivo ({len(events)} messaggi trovati)."
        except Exception as exc:
            return [], f"Errore IMAP: {exc}"

    def test_connection(self) -> Dict[str, Any]:
        """Verifica i canali Fiverr reali configurati."""
        if self.settings.fiverr_api_endpoint:
            items, events, note, ok = self._fetch_custom_api()
            return {"ok": ok, "mode": "live" if ok else "error", "message": note}
        if self.settings.fiverr_imap_user and self.settings.fiverr_imap_password:
            _ev, note = self.poll_imap_notifications(limit=1, mark_seen=False)
            ok = "Errore IMAP" not in note
            return {"ok": ok, "mode": "imap" if ok else "error", "message": note}
        stored = self.storage.load_fiverr_gigs()
        if stored:
            return {"ok": True, "mode": "manual", "message": f"Archivio locale attivo ({len(stored)} gig reali)."}
        if self.settings.fiverr_webhook_secret:
            return {"ok": True, "mode": "webhook", "message": "Webhook Fiverr pronto su POST /api/webhooks/fiverr."}
        if self.settings.fiverr_api_key:
            return {
                "ok": False,
                "mode": "partial",
                "message": "Token Fiverr salvato, ma serve anche l'Endpoint API (oppure Email IMAP / Webhook) per leggere i messaggi.",
            }
        return {
            "ok": False,
            "mode": "unconfigured",
            "message": "Non collegato. Configura API/Endpoint, Email IMAP Fiverr o Webhook.",
        }

    @staticmethod
    def _map_gig_dict(row: Dict[str, Any], source: str = "api") -> ProjectItem:
        now = datetime.now(timezone.utc).isoformat()
        return ProjectItem(
            id=str(row.get("id") or f"fv-{uuid.uuid4().hex[:8]}"),
            platform="fiverr",
            title=str(row.get("title") or "Gig Fiverr"),
            item_type="gig",
            summary=str(row.get("summary") or row.get("description") or ""),
            description_length=len(str(row.get("description") or row.get("summary") or "")),
            url=str(row.get("url") or "https://www.fiverr.com/"),
            downloads=int(row.get("impressions") or row.get("views") or 0),
            followers=int(row.get("saves") or row.get("favorites") or 0),
            orders=int(row.get("orders") or 0),
            active_orders=int(row.get("active_orders") or 0),
            rating=float(row.get("rating") or 0.0),
            reviews_count=int(row.get("reviews") or 0),
            price_usd=float(row.get("price") or row.get("price_usd") or 0.0),
            delivery_days=int(row.get("delivery_days") or 5),
            response_rate=float(row.get("response_rate") or 0.0),
            categories=list(row.get("categories") or ["fiverr"]),
            published_at=str(row.get("published_at") or now),
            updated_at=str(row.get("updated_at") or now),
            status=str(row.get("status") or "active"),
            source=source,
        )
