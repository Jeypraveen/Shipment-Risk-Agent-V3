import httpx
from datetime import datetime, timezone
from app.services.cache import cache_get, cache_set

OPENSKY_URL = "https://opensky-network.org/api/states/all"


def _mock_flight_position(flight_number: str, dest_lat: float, dest_lon: float) -> dict:
    seed = sum(ord(c) for c in str(flight_number)) % 100
    lat = dest_lat - 5 + seed * 0.03
    lon = dest_lon - 6 + seed * 0.04

    return {
        "lat": round(lat, 4),
        "lon": round(lon, 4),
        "altitude_m": 9800 + (seed * 10),
        "velocity_mps": 220 + (seed % 25),
        "heading": (seed * 9) % 360,
        "last_updated": datetime.now(timezone.utc).isoformat(),
        "_source": "mock",
        "fallback_reason": "No live OpenSky match found for flight number",
    }


async def get_flight_position(flight_number: str, dest_lat: float, dest_lon: float) -> dict:
    cache_key = f"flight:{flight_number}"
    cached = await cache_get(cache_key)
    if cached:
        return {**cached, "_source": "cache"}

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(OPENSKY_URL)
            resp.raise_for_status()
            data = resp.json()

        for state in data.get("states", []) or []:
            callsign = (state[1] or "").strip()
            lon = state[5]
            lat = state[6]
            altitude = state[7]
            velocity = state[9]
            heading = state[10]

            if not callsign:
                continue

            if flight_number.lower() in callsign.lower():
                result = {
                    "lat": lat,
                    "lon": lon,
                    "altitude_m": altitude,
                    "velocity_mps": velocity,
                    "heading": heading,
                    "last_updated": datetime.now(timezone.utc).isoformat(),
                    "_source": "live",
                    "fallback_reason": None,
                }
                await cache_set(cache_key, result, 120)
                return result

    except Exception as e:
        mock = _mock_flight_position(flight_number, dest_lat, dest_lon)
        mock["fallback_reason"] = f"OpenSky fetch failed: {type(e).__name__}"
        await cache_set(cache_key, mock, 120)
        return mock

    mock = _mock_flight_position(flight_number, dest_lat, dest_lon)
    await cache_set(cache_key, mock, 120)
    return mock