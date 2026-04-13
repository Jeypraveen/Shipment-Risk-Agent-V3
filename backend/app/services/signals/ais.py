import math
from datetime import datetime, timezone
from typing import Optional

from app.services.cache import cache_get, cache_set
from app.config import get_settings

settings = get_settings()
ANCHOR_SPEED_THRESHOLD = 1.0  # kept for compatibility


def _haversine_nm(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 3440.065  # nautical miles
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _mock_position(mmsi: str, dest_lat: float, dest_lon: float) -> dict:
    seed = sum(ord(c) for c in str(mmsi)) % 100
    lat = dest_lat - 2 + seed * 0.04
    lon = dest_lon - 3 + seed * 0.06
    dist = round(_haversine_nm(lat, lon, dest_lat, dest_lon), 1)

    return {
        "lat": round(lat, 4),
        "lon": round(lon, 4),
        "speed_knots": round(12.4 + (seed % 5), 1),
        "heading": (seed * 7) % 360,
        "distance_to_port_nm": dist,
        "last_updated": datetime.now(timezone.utc).isoformat(),
        "_source": "mock",
        "live_attempted": False,
        "fallback_reason": "AIS disabled for stable project flow; using deterministic mock vessel position",
        "live_mode": None,
        "matched_mmsi": None,
    }


async def get_vessel_position(mmsi: str, dest_lat: float, dest_lon: float) -> Optional[dict]:
    cache_key = f"ais:vessel:{mmsi}"
    cached = await cache_get(cache_key)
    if cached:
        return {**cached, "_source": "cache"}

    mock = _mock_position(mmsi, dest_lat, dest_lon)
    await cache_set(cache_key, mock, settings.CACHE_TTL_AIS)
    return mock


async def get_port_congestion(port_lat: float, port_lon: float, radius_deg: float = 0.4) -> dict:
    cache_key = f"ais:port:{port_lat:.1f}:{port_lon:.1f}"
    cached = await cache_get(cache_key)
    if cached:
        return {**cached, "_source": "cache"}

    seed = int(abs(port_lat * 100 + port_lon * 100)) % 10

    result = {
        "vessels_at_anchor": 5 + (seed % 4),
        "avg_docking_wait_hours": round(4.0 + (seed * 0.4), 1),
        "_source": "mock",
        "live_attempted": False,
        "fallback_reason": "AIS disabled for stable project flow; using deterministic mock congestion",
    }

    await cache_set(cache_key, result, settings.CACHE_TTL_AIS)
    return result