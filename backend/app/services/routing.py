import math
import httpx
from app.config import get_settings

settings = get_settings()
ORS_URL = "https://api.openrouteservice.org/v2/matrix/driving-car"

# max_teu = maximum vessel size the port can handle
ALTERNATE_PORTS: list[dict] = [
    {"name": "Port of Salalah",        "code": "OMSLL", "lat": 16.9357, "lon": 54.0088,   "max_teu": 20000},
    {"name": "Port of Sohar",          "code": "OMSOH", "lat": 24.3478, "lon": 56.6196,   "max_teu": 9000},
    {"name": "Port of Khor Fakkan",    "code": "AEKHF", "lat": 25.3472, "lon": 56.3617,   "max_teu": 14000},
    {"name": "Port of Colombo",        "code": "LKCMB", "lat": 6.9271,  "lon": 79.8612,   "max_teu": 18000},
    {"name": "Port of Singapore",      "code": "SGSIN", "lat": 1.2897,  "lon": 103.8501,  "max_teu": 24000},
    {"name": "Port of Rotterdam",      "code": "NLRTM", "lat": 51.9225, "lon": 4.4792,    "max_teu": 24000},
    {"name": "Port of Antwerp",        "code": "BEANR", "lat": 51.2213, "lon": 4.4051,    "max_teu": 24000},
    {"name": "Port of Hamburg",        "code": "DEHAM", "lat": 53.5753, "lon": 10.0153,   "max_teu": 20000},
    {"name": "Port of Tanjung Pelepas","code": "MYPTP", "lat": 1.3631,  "lon": 103.5523,  "max_teu": 21000},
    {"name": "Port of Busan",          "code": "KRPUS", "lat": 35.1008, "lon": 129.0403,  "max_teu": 24000},
    {"name": "Port of Los Angeles",    "code": "USLAX", "lat": 33.7395, "lon": -118.2706, "max_teu": 20000},
    {"name": "Port of Long Beach",     "code": "USLGB", "lat": 33.7543, "lon": -118.2165, "max_teu": 20000},
]


def _haversine_nm(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    R = 3440.065
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dl / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


async def find_alternative_port(
    vessel_lat: float,
    vessel_lon: float,
    destination_code: str,
    vessel_size_teu: int | None = 0,
) -> tuple[str | None, float | None]:
    """
    Finds closest viable alternate port, filtered by vessel TEU capacity.
    If no TEU-compatible port found, falls back to nearest regardless of size.
    """

    vessel_size_teu = vessel_size_teu or 0

    # Exclude current destination
    candidates = [p for p in ALTERNATE_PORTS if p["code"] != destination_code]
    if not candidates:
        return None, None

    # Filter by vessel size — only ports that can handle this vessel
    if vessel_size_teu > 0:
        teu_compatible = [p for p in candidates if p["max_teu"] >= vessel_size_teu]
        if teu_compatible:
            candidates = teu_compatible

    # Sort by straight-line distance from vessel current position
    for p in candidates:
        p["_dist_nm"] = _haversine_nm(vessel_lat, vessel_lon, p["lat"], p["lon"])
    candidates.sort(key=lambda x: x["_dist_nm"])
    best = candidates[0]

    if settings.ORS_API_KEY:
        try:
            async with httpx.AsyncClient(timeout=6.0, verify=False) as client:
                resp = await client.post(
                    ORS_URL,
                    headers={"Authorization": settings.ORS_API_KEY},
                    json={
                        "locations": [
                            [vessel_lon, vessel_lat],
                            [best["lon"], best["lat"]],
                        ],
                        "metrics": ["distance"],
                        "units": "m",
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                dist_m = data["distances"][0][1]
                dist_nm = round(dist_m / 1852, 0)
                return best["name"], dist_nm
        except Exception:
            pass

    return best["name"], round(best["_dist_nm"], 0)