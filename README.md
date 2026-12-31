# ModGest

Dashboard desktop/web locale in **Python + FastAPI** (zero build step Node/npm) che **parte completamente vuota** all'installazione — nessun progetto finto o dato placeholder. Collega i tuoi account reali di **Modrinth**, **CurseForge** e **Fiverr** dalla schermata **Impostazioni**. Il **Bot Telegram** è già preimpostato in ModGest.

---

## Avvio rapido

```powershell
cd C:\Users\spine\.gemini\antigravity\scratch\creatorpulse_hub
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

---

## Funzionalità principali
- **Nessun doppione**: i progetti presenti sia su Modrinth sia su CurseForge vengono uniti automaticamente in un'unica riga, e nel modal dettagli trovi entrambi i pulsanti **Apri su Modrinth** e **Apri su CurseForge**.
- **Idee & Trend → Nuovi Pack Accattivanti**: genera nuovi concept originali di modpack, datapack e resource pack con pulsante **Genera nuove idee pack**.
- **Bot Telegram preimpostato**: gestito automaticamente da ModGest senza dover inserire token/ID in *Impostazioni*.
- **Messaggi Fiverr reali**: supporta Endpoint API + Token, Email ufficiali via IMAP SSL (`fiverr.com`) e Webhook locale `POST /api/webhooks/fiverr`.
