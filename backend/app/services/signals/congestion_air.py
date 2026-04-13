"""
Air / airport congestion intelligence module.
Primary source: FAA NAS (National Airspace System) status — free, no key needed
  https://nasstatus.faa.gov/api/airport-status-information
Fallback: deterministic mock with time-of-day factor.

Provides structured airport congestion signals consumed by flight_scorer.py.
US airports: live FAA NAS delay data.
Non-US airports: reasonable mock / AviationStack enrichment.
"""

import httpx
from datetime import datetime, timezone
from typing import Optional

from app.services.cache import cache_get, cache_set
from app.constants import US_AIRPORT_FAA_CODES
from app.config import get_settings
from app.utils.logger import logger

settings = get_settings()

FAA_NAS_URL = "https://nasstatus.faa.gov/api/airport-status-information"
AVIATIONSTACK_URL = "http://api.aviationstack.com/v1/flights"


def _is_us_airport(icao_code: str) -> bool:
    """Return True if ICAO code starts with K (CONUS US airports)."""
    return icao_code.upper().startswith("K")


def _mock_airport_congestion(airport_code: str) -> dict:
    """Deterministic mock — same airport always same baseline, varies by time."""
    hour = datetime.now(timezone.utc).hour
    seed = sum(ord(c) for c in str(airport_code)) % 100
    base = seed / 100

    # Congestion peaks at morning/evening banks
    time_factor = 0.8 if (hour in range(6, 10) or hour in range(16, 21)) else 0.4

    level = round(min(base * time_factor, 1.0), 2)
    dep_delay = round(level * 90)   # up to 90 min mock delay
    arr_delay = round(dep_delay * 0.8)

    return {
        "airport_congestion_level": level,
        "departure_delay_avg_min": dep_delay,
        "arrival_delay_avg_min": arr_delay,
        "ground_stop_active": seed > 95,
        "gdp_active": seed > 88,         # Ground Delay Program
        "nas_reason": "mock" if level < 0.5 else "VOL:WEATHER",
        "data_source": "mock",
        "_source": "mock",
    }


async def _fetch_faa_nas_status(iata_code: str) -> Optional[dict]:
    """
    Fetch FAA NAS airport status for a US airport.
    Returns parsed delay info or None if unavailable.
    FAA endpoint is free, unauthenticated, JSON.
    """
    try:
        async with httpx.AsyncClient(timeout=12.0, verify=False) as client:
            resp = await client.get(
                FAA_NAS_URL,
                params={"airport": iata_code},
                headers={"Accept": "application/json"},
            )
            if resp.status_code != 200:
                logger.warning(f"FAA NAS returned {resp.status_code} for {iata_code}")
                return None

            data = resp.json()
            # FAA response: list of airport status dicts
            if not data:
                return None

            airport = data[0] if isinstance(data, list) else data
            status = airport.get("status") or {}
            delays = airport.get("delays") or {}

            # Parse delay info
            dep_delay_min = 0
            arr_delay_min = 0
            ground_stop = False
            gdp_active = False
            nas_reason = "No delays"

            # Check Ground Stop
            if "groundStop" in delays:
                ground_stop = True
                gs = delays["groundStop"]
                if isinstance(gs, list) and gs:
                    nas_reason = gs[0].get("reason", "GROUND_STOP")
                    dep_delay_min = 120  # ground stop = severe delay

            # Check Ground Delay Program
            if "groundDelay" in delays:
                gdp_active = True
                gd = delays["groundDelay"]
                if isinstance(gd, list) and gd:
                    avg_str = gd[0].get("avgDelay", "0") or "0"
                    # "1:30" format → minutes
                    try:
                        parts = str(avg_str).split(":")
                        if len(parts) == 2:
                            dep_delay_min = max(dep_delay_min, int(parts[0]) * 60 + int(parts[1]))
                        else:
                            dep_delay_min = max(dep_delay_min, int(avg_str))
                    except (ValueError, TypeError):
                        dep_delay_min = max(dep_delay_min, 45)
                    nas_reason = gd[0].get("reason", "GDP")

            # Check Arrival/Departure Delays
            if "arriveDeparture" in delays:
                ad = delays["arriveDeparture"]
                if isinstance(ad, list) and ad:
                    for item in ad:
                        min_str = item.get("min", "0") or "0"
                        max_str = item.get("max", "0") or "0"
                        try:
                            arr_delay_min = max(arr_delay_min, int(min_str))
                        except (ValueError, TypeError):
                            pass
                    if not nas_reason or nas_reason == "No delays":
                        nas_reason = ad[0].get("reason", "ATC")

            arr_delay_min = max(arr_delay_min, round(dep_delay_min * 0.7))

            # Congestion level from delay severity
            if dep_delay_min >= 120 or ground_stop:
                congestion_level = 0.9
            elif dep_delay_min >= 60 or gdp_active:
                congestion_level = 0.65
            elif dep_delay_min >= 30:
                congestion_level = 0.4
            elif dep_delay_min >= 15:
                congestion_level = 0.25
            else:
                congestion_level = 0.1

            return {
                "airport_congestion_level": round(congestion_level, 2),
                "departure_delay_avg_min": dep_delay_min,
                "arrival_delay_avg_min": arr_delay_min,
                "ground_stop_active": ground_stop,
                "gdp_active": gdp_active,
                "nas_reason": nas_reason,
                "data_source": "faa_nas",
                "_source": "live",
            }

    except Exception as e:
        logger.warning(f"FAA NAS fetch error for {iata_code}: {e}")
        return None


async def fetch_airport_congestion(
    icao_code: str,
    airport_name: str = "",
) -> dict:
    """
    Main entry point: fetch airport congestion signals.
    US airports: FAA NAS → mock fallback
    Non-US airports: mock (future: integrate Eurocontrol NMOC or OAG)
    """
    cache_key = f"airport_congestion:{icao_code}:{datetime.now(timezone.utc).hour}"
    cached = await cache_get(cache_key)
    if cached:
        return {**cached, "_source": "cache"}

    result: Optional[dict] = None

    if _is_us_airport(icao_code):
        iata = US_AIRPORT_FAA_CODES.get(icao_code.upper())
        if iata:
            result = await _fetch_faa_nas_status(iata)
            if result:
                logger.info(
                    f"FAA NAS congestion for {icao_code} ({iata}): "
                    f"level={result['airport_congestion_level']:.0%}, "
                    f"dep_delay={result['departure_delay_avg_min']}min, "
                    f"ground_stop={result['ground_stop_active']}"
                )
        else:
            logger.info(f"US airport {icao_code} not in FAA code map — using mock")

    if result is None:
        result = _mock_airport_congestion(icao_code)

    await cache_set(cache_key, result, settings.CACHE_TTL_CONGESTION)
    return result
