import math
import httpx
from typing import Optional
from app.config import get_settings

settings = get_settings()
ORS_URL = "https://api.openrouteservice.org/v2/matrix/driving-car"
ORS_DIRECTIONS_URL = "https://api.openrouteservice.org/v2/directions/driving-car"

ALTERNATE_PORTS: list[dict] = [
    {"name": "Port of Salalah",        "code": "OMSLL", "lat": 16.9357, "lon": 54.0088,   "max_teu": 20000},
    {"name": "Port of Sohar",          "code": "OMSOH", "lat": 24.3478, "lon": 56.6196,   "max_teu": 9000},
    {"name": "Port of Khor Fakkan",    "code": "AEKHF", "lat": 25.3472, "lon": 56.3617,   "max_teu": 14000},
    {"name": "Port of Colombo",        "code": "LKCMB", "lat": 6.9271,  "lon": 79.8612,   "max_teu": 18000},
    {"name": "Port of Singapore",      "code": "SGSIN", "lat": 1.2897,  "lon": 103.8501,  "max_teu": 24000},
    {"name": "Port of Rotterdam",      "code": "NLRTM", "lat": 51.9225, "lon": 4.4792,    "max_teu": 24000},
    {"name": "Port of Antwerp",        "code": "BEANR", "lat": 51.2213, "lon": 4.4051,    "max_teu": 24000},
    {"name": "Port of Hamburg",        "code": "DEHAM", "lat": 53.5753, "lon": 10.0153,   "max_teu": 20000},
    {"name": "Port of Tanjung Pelepas", "code": "MYPTP", "lat": 1.3631,  "lon": 103.5523,  "max_teu": 21000},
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


def _decode_polyline(encoded: str, precision: int = 5) -> list[list[float]]:
    coordinates: list[list[float]] = []
    index = lat = lng = 0
    factor = 10 ** precision
    while index < len(encoded):
        result = shift = 0
        while True:
            b = ord(encoded[index]) - 63
            index += 1
            result |= (b & 0x1F) << shift
            shift += 5
            if b < 0x20:
                break
        lat += ~(result >> 1) if result & 1 else (result >> 1)
        result = shift = 0
        while True:
            b = ord(encoded[index]) - 63
            index += 1
            result |= (b & 0x1F) << shift
            shift += 5
            if b < 0x20:
                break
        lng += ~(result >> 1) if result & 1 else (result >> 1)
        coordinates.append([lat / factor, lng / factor])
    return coordinates


def _curve_points(origin_lat: float, origin_lon: float, dest_lat: float, dest_lon: float, bend: float = 0.22) -> list[list[float]]:
    mid_lat = (origin_lat + dest_lat) / 2
    mid_lon = (origin_lon + dest_lon) / 2
    dlat = dest_lat - origin_lat
    dlon = dest_lon - origin_lon
    ctrl_lat = mid_lat + (dlon * bend)
    ctrl_lon = mid_lon - (dlat * bend)
    points: list[list[float]] = []
    for i in range(25):
        t = i / 24
        lat = (1 - t) * (1 - t) * origin_lat + 2 * (1 - t) * t * ctrl_lat + t * t * dest_lat
        lon = (1 - t) * (1 - t) * origin_lon + 2 * (1 - t) * t * ctrl_lon + t * t * dest_lon
        points.append([lat, lon])
    return points


async def _call_ors_directions(origin_lat: float, origin_lon: float, dest_lat: float, dest_lon: float) -> list[list[float]]:
    if not settings.ORS_API_KEY:
        return []
    try:
        async with httpx.AsyncClient(timeout=20.0, verify=False) as client:
            resp = await client.post(
                ORS_DIRECTIONS_URL,
                headers={"Authorization": settings.ORS_API_KEY, "Content-Type": "application/json"},
                json={
                    "coordinates": [[origin_lon, origin_lat], [dest_lon, dest_lat]],
                    "instructions": False,
                    "preference": "recommended",
                },
            )
            resp.raise_for_status()
            geometry = resp.json()["routes"][0].get("geometry")
            return _decode_polyline(geometry) if geometry else []
    except Exception:
        return []


async def build_sea_visual_routes(
    origin_lat: float,
    origin_lon: float,
    dest_lat: float,
    dest_lon: float,
    alt_port_name: Optional[str] = None,
) -> dict:
    original_points = await _call_ors_directions(origin_lat, origin_lon, dest_lat, dest_lon)
    if not original_points:
        original_points = _curve_points(origin_lat, origin_lon, dest_lat, dest_lon, bend=0.18)

    reroute_points: list[list[float]] = []
    rerouting_active = False
    rerouting_label = None

    if alt_port_name:
        alt = next((p for p in ALTERNATE_PORTS if p['name'] == alt_port_name), None)
        if alt:
            reroute_points = await _call_ors_directions(origin_lat, origin_lon, alt['lat'], alt['lon'])
            if not reroute_points:
                reroute_points = _curve_points(origin_lat, origin_lon, alt['lat'], alt['lon'], bend=0.28)
            rerouting_active = True
            rerouting_label = f"Route changed from original to reroute via {alt_port_name}"

    return {
        "route_points": original_points,
        "reroute_route_points": reroute_points,
        "rerouting_active": rerouting_active,
        "rerouting_label": rerouting_label,
    }


async def find_alternative_port(
    vessel_lat: float,
    vessel_lon: float,
    destination_code: str,
    vessel_size_teu: int | None = 0,
) -> tuple[str | None, float | None]:
    vessel_size_teu = vessel_size_teu or 0
    candidates = [p for p in ALTERNATE_PORTS if p["code"] != destination_code]
    if not candidates:
        return None, None

    if vessel_size_teu > 0:
        teu_compatible = [p for p in candidates if p["max_teu"] >= vessel_size_teu]
        if teu_compatible:
            candidates = teu_compatible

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
                        "locations": [[vessel_lon, vessel_lat], [best["lon"], best["lat"]]],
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
