def _clean_api_secret(value: Any, current: str = "") -> str:
  if not isinstance(value, str):
    return current
  cleaned = value.strip()
  if not cleaned:
    return current
  # Se la UI rimanda indietro una stringa mascherata, mantieni quella già in sessione
  if "•" in cleaned or "…" in cleaned:
    return current
  # Blocca caratteri non Latin-1 che farebbero crashare gli header HTTP
  try:
    cleaned.encode("latin-1")
  except UnicodeEncodeError:
    raise HTTPException(
        status_code=400,
        detail="La chiave API contiene caratteri non validi (non Latin-1).",
    )
  return cleaned
