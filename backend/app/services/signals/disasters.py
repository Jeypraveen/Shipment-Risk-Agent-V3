import httpx
import math
import asyncio
from app.services.cache import cache_get, cache_set
from app.config import get_settings
from app.utils.logger import logger

settings = get_settings()
BASE_URL = "https://www.gdacs.org/gdacsapi/api/events/geteventlist/SEARCH"

def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculates the great-circle distance between two points in kilometers."""
    R = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

async def fetch_disasters(lat: float, lon: float) -> dict:
    cache_key = f"gdacs:{lat:.1f}:{lon:.1f}"
    cached = await cache_get(cache_key)
    if cached:
        return {**cached, "_source": "cache"}

    params = {
        "eventlist": "TC,EQ,TS,FL",   # Tropical Cyclone, Earthquake, Tsunami, Flood
        "alertlevel": "green,orange,red",
        "fromdate": "",
        "todate": "",
        "country": "",
        "limit": 50,
    }

    result = {
        "cyclone_proximity_km": 9999,
        "cyclone_category": 0,
        "earthquake_magnitude": 0,
        "tsunami_warning": False,
        "flood_alert": False,
        "_source": "live",
    }

    try:
        # Added verify=False for Windows SSL compatibility and increased timeout to 30s
        async with httpx.AsyncClient(timeout=30.0, verify=False) as client:
            resp = await client.get(BASE_URL, params=params)
            resp.raise_for_status()
            data = resp.json()

        for event in data.get("features", []):
            props = event.get("properties", {})
            geom = event.get("geometry", {})
            coords = geom.get("coordinates", [None, None])
            
            # Ensure coordinates are valid list with floats
            if not coords or len(coords) < 2 or coords[0] is None or coords[1] is None:
                continue

            dist = _haversine_km(lat, lon, float(coords[1]), float(coords[0]))
            etype = props.get("eventtype", "")
            alert = props.get("alertlevel", "").lower()

            # 1. Tropical Cyclone logic
            if etype == "TC" and dist < result["cyclone_proximity_km"]:
                result["cyclone_proximity_km"] = round(dist)
                result["cyclone_category"] = {"red": 3, "orange": 2, "green": 1}.get(alert, 1)

            # 2. Earthquake logic (within 500km)
            if etype == "EQ":
                severity_data = props.get("severitydata", {}) or {}
                mag = float(severity_data.get("severity", 0) or 0)
                if mag > result["earthquake_magnitude"] and dist < 500:
                    result["earthquake_magnitude"] = mag

            # 3. Tsunami logic (within 1000km)
            if etype == "TS" and dist < 1000:
                result["tsunami_warning"] = True

            # 4. Flood logic (within 200km)
            if etype == "FL" and dist < 200:
                result["flood_alert"] = True

        await cache_set(cache_key, result, settings.CACHE_TTL_DISASTERS)
        return result

    except Exception as e:
        logger.error(f"GDACS fetch error for {lat}, {lon}: {e}")
        result["_source"] = "error"
        result["_error"] = str(e)
        return result