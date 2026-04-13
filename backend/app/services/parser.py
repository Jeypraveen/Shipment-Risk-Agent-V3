import re
from app.models.schemas import ParsedRequest

# Known port aliases for fuzzy matching
PORT_ALIASES: dict[str, str] = {
    "jebel ali": "AEJEA", "dubai": "AEJEA",
    "singapore": "SGSIN", "sing": "SGSIN",
    "shanghai": "CNSHA", "shang": "CNSHA",
    "rotterdam": "NLRTM", "rotter": "NLRTM",
    "hamburg": "DEHAM",
    "los angeles": "USLAX", "la": "USLAX",
    "long beach": "USLGB",
    "hong kong": "HKHKG", "hk": "HKHKG",
    "busan": "KRPUS",
    "ningbo": "CNNGB",
    "antwerp": "BEANR",
    "port klang": "MYPKG",
    "tanjung pelepas": "MYPTP",
    "colombo": "LKCMB",
    "salalah": "OMSLL",
    "sohar": "OMSOH",
    "khor fakkan": "AEKHF",
    "mumbai": "INBOM", "nhava sheva": "INNSA",
    "chennai": "INMAA",
}

URGENCY_WORDS = {"urgent", "asap", "critical", "emergency", "immediately", "now", "today", "tomorrow"}

CARGO_HINTS = {
    "perishable": "perishables", "fresh": "perishables", "food": "perishables",
    "refrigerated": "perishables", "frozen": "perishables",
    "electronics": "electronics", "semiconductor": "electronics",
    "hazmat": "hazmat", "chemical": "hazmat", "dangerous": "hazmat",
    "vehicle": "vehicles", "car": "vehicles", "automobile": "vehicles",
    "bulk": "bulk", "grain": "bulk", "ore": "bulk",
}


def parse_request(query: str, override_id: str | None = None) -> ParsedRequest:
    text = query.lower()

    # Shipment ID  — match #12345 or SHP-12345 or standalone digits 4-8 chars
    shipment_id = override_id
    if not shipment_id:
        id_match = re.search(r"(?:#|shp[-_]?|shipment\s*)(\w{4,12})", text, re.I)
        if id_match:
            shipment_id = id_match.group(1).upper()

    # Destination port
    destination_port = None
    for alias, code in PORT_ALIASES.items():
        if alias in text:
            destination_port = code
            break

    # Arrival date — "in N days" or "on Friday" or ISO date
    arrival_date = None
    days_match = re.search(r"in\s+(\d+)\s+days?", text)
    if days_match:
        from datetime import datetime, timedelta, timezone
        days = int(days_match.group(1))
        arrival_date = (datetime.now(timezone.utc) + timedelta(days=days)).strftime("%Y-%m-%d")

    weekday_match = re.search(
        r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", text
    )
    if weekday_match and not arrival_date:
        arrival_date = weekday_match.group(1).capitalize()

    iso_match = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", text)
    if iso_match and not arrival_date:
        arrival_date = iso_match.group(1)

    # Cargo hint
    cargo_hint = None
    for keyword, cargo_type in CARGO_HINTS.items():
        if keyword in text:
            cargo_hint = cargo_type
            break

    # Urgency
    urgency = any(w in text.split() for w in URGENCY_WORDS)

    return ParsedRequest(
        shipment_id=shipment_id,
        destination_port=destination_port,
        arrival_date=arrival_date,
        cargo_hint=cargo_hint,
        urgency=urgency,
    )
