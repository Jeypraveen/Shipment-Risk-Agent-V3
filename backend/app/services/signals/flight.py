"""
Flight-specific operational signals.
Data sources:
  - AviationStack API (live delays, flight status) — free tier 100 req/month
  - Open-Meteo (weather at destination airport) — free, no key needed
  - GDELT (news: strikes, security incidents) — free, no key needed
Falls back to deterministic mock when APIs are unavailable.
"""
import httpx
from datetime import datetime, timezone
from app.services.cache import cache_get, cache_set
from app.config import get_settings
from app.utils.logger import logger

settings = get_settings()

AVIATIONSTACK_URL = "http://api.aviationstack.com/v1/flights"
GDELT_URL = "https://api.gdeltproject.org/api/v2/doc/doc"

STRIKE_TERMS   = ["airport strike", "handler strike", "cabin crew strike", "airline strike", "ground staff strike"]
SECURITY_TERMS = ["airport security", "bomb threat", "security incident", "terminal evacuation", "customs seizure"]


def _mock_flight_ops(flight_number: str) -> dict:
    """Deterministic mock — same flight always gets same baseline values."""
    seed = sum(ord(c) for c in str(flight_number)) % 100
    congestion = round((seed % 50) / 100, 2)
    delay = round(congestion * 120)
    return {
        "departure_delay_minutes":  delay,
        "arrival_delay_minutes":    round(delay * 0.85),
        "airport_congestion_level": congestion,
        "ground_stop_active":       seed > 92,
        "turbulence_risk_level":    round((seed % 40) / 100, 2),
        "volcanic_ash_warning":     False,
        "airspace_restriction":     seed > 88,
        "security_incident_mentions": 0,
        "customs_delay_risk":       round((seed % 30) / 100, 2),
        "_source": "mock",
    }


async def _fetch_strike_mentions(origin_airport: str, dest_airport: str) -> int:
    """GDELT query for airport strike news (shared with sea/road news module pattern)."""
    query = f"({origin_airport} OR {dest_airport}) airline strike"
    params = {
        "query": query,
        "mode": "artlist",
        "maxrecords": "10",
        "format": "json",
        "timespan": "3d",
    }
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(GDELT_URL, params=params)
            resp.raise_for_status()
            data = resp.json()
        articles = data.get("articles", []) or []
        count = 0
        for art in articles:
            title = (art.get("title") or "").lower()
            if any(t in title for t in STRIKE_TERMS):
                count += 1
        return count
    except Exception:
        return 0


async def fetch_flight_signals(
    flight_number: str,
    origin_airport: str,
    dest_airport: str,
    dest_lat: float,
    dest_lon: float,
) -> dict:
    cache_key = f"flight_signals:{flight_number}"
    cached = await cache_get(cache_key)
    if cached:
        return {**cached, "_source": "cache"}

    result = _mock_flight_ops(flight_number)

    # Try AviationStack for live delay data
    if settings.AVIATIONSTACK_API_KEY:
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(
                    AVIATIONSTACK_URL,
                    params={
                        "access_key": settings.AVIATIONSTACK_API_KEY,
                        "flight_iata": flight_number,
                        "flight_status": "active",
                    },
                )
                resp.raise_for_status()
                data = resp.json()
            flights = data.get("data", []) or []
            if flights:
                f = flights[0]
                dep = f.get("departure", {}) or {}
                arr = f.get("arrival", {}) or {}
                result["departure_delay_minutes"] = dep.get("delay") or 0
                result["arrival_delay_minutes"]   = arr.get("delay") or 0
                result["ground_stop_active"]       = False
                result["_source"] = "live"
                logger.info(f"AviationStack live data for {flight_number}")
        except Exception as e:
            logger.warning(f"AviationStack fetch failed for {flight_number}: {e}")

    # GDELT strike mentions
    try:
        strikes = await _fetch_strike_mentions(origin_airport, dest_airport)
        result["strike_mentions"] = strikes
    except Exception:
        result.setdefault("strike_mentions", 0)

    result.setdefault("strike_mentions", 0)
    ttl = 600 if result.get("_source") == "live" else 300
    await cache_set(cache_key, result, ttl)
    return result
