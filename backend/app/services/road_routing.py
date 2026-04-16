import math
import httpx
from typing import List, Optional
from app.config import get_settings
from app.services.cache import cache_get, cache_set

settings = get_settings()
ORS_DIRECTIONS = "https://api.openrouteservice.org/v2/directions/driving-hgv"
AVG_TRUCK_SPEED_KMH = 65.0


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    R = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _format_duration(hours: float) -> str:
    h = int(hours)
    m = int((hours % 1) * 60)
    return f"{h}h {m:02d}m"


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


def _fallback_curve_points(origin_lat: float, origin_lon: float, dest_lat: float, dest_lon: float, bend: float = 0.18) -> list[list[float]]:
    mid_lat = (origin_lat + dest_lat) / 2
    mid_lon = (origin_lon + dest_lon) / 2
    dlat = dest_lat - origin_lat
    dlon = dest_lon - origin_lon
    ctrl_lat = mid_lat + (dlon * bend)
    ctrl_lon = mid_lon - (dlat * bend)

    pts: list[list[float]] = []
    for i in range(21):
        t = i / 20
        lat = (1 - t) * (1 - t) * origin_lat + 2 * (1 - t) * t * ctrl_lat + t * t * dest_lat
        lon = (1 - t) * (1 - t) * origin_lon + 2 * (1 - t) * t * ctrl_lon + t * t * dest_lon
        pts.append([lat, lon])
    return pts


def _offset_midpoint(origin_lat: float, origin_lon: float, dest_lat: float, dest_lon: float, offset_scale: float = 0.22) -> tuple[float, float]:
    mid_lat = (origin_lat + dest_lat) / 2
    mid_lon = (origin_lon + dest_lon) / 2
    dlat = dest_lat - origin_lat
    dlon = dest_lon - origin_lon
    return mid_lat + (dlon * offset_scale), mid_lon - (dlat * offset_scale)


async def _call_ors(origin_lat, origin_lon, dest_lat, dest_lon, via_points: Optional[list[list[float]]] = None) -> dict | None:
    if not settings.ORS_API_KEY:
        return None

    coordinates = [[origin_lon, origin_lat]]
    for vp in via_points or []:
        coordinates.append(vp)
    coordinates.append([dest_lon, dest_lat])

    body = {
        "coordinates": coordinates,
        "units": "km",
        "instructions": False,
        "preference": "recommended",
    }

    try:
        async with httpx.AsyncClient(timeout=30.0, verify=False) as client:
            resp = await client.post(
                ORS_DIRECTIONS,
                headers={
                    "Authorization": settings.ORS_API_KEY,
                    "Content-Type": "application/json",
                },
                json=body,
            )
            resp.raise_for_status()
            route = resp.json()["routes"][0]
            summary = route.get("summary", {})
            geometry = route.get("geometry")
            points = _decode_polyline(geometry) if geometry else []
            return {
                "distance_km": round(summary.get("distance", 0.0), 1),
                "duration_h": summary.get("duration", 0.0) / 3600 if summary.get("duration") else 0.0,
                "route_points": points,
            }
    except Exception:
        return None


async def get_road_route_from_current(
    current_lat: float, current_lon: float,
    dest_lat: float, dest_lon: float,
    traffic_congestion_level: float = 0.0,
    congestion_delay_hours: float = 0.0,
    accident_mentions: int = 0,
    road_closure_detected: bool = False,
) -> dict:
    straight_km = _haversine_km(current_lat, current_lon, dest_lat, dest_lon)
    remaining_km = round(straight_km * 1.3, 1)
    base_hours = remaining_km / AVG_TRUCK_SPEED_KMH
    delay_hours = congestion_delay_hours

    if accident_mentions > 0:
        delay_hours += min(accident_mentions * 0.5, 2.0)
    if road_closure_detected:
        delay_hours += 1.5

    if traffic_congestion_level > 0.8:
        base_hours *= 1.4
    elif traffic_congestion_level > 0.5:
        base_hours *= 1.2
    elif traffic_congestion_level > 0.3:
        base_hours *= 1.1

    total_hours = base_hours + delay_hours

    return {
        "remaining_distance_km": remaining_km,
        "estimated_arrival_hours": round(total_hours, 2),
        "estimated_arrival_formatted": _format_duration(total_hours),
        "delay_buffer_hours": round(delay_hours, 2),
        "_source": "current_position",
    }


async def get_road_route(
    origin_lat: float, origin_lon: float,
    dest_lat: float, dest_lon: float,
    closure_detected: bool = False,
    high_congestion: bool = False,
) -> dict:
    cache_key = f"route:{origin_lat:.2f}:{origin_lon:.2f}:{dest_lat:.2f}:{dest_lon:.2f}:closure={closure_detected}:cong={high_congestion}"
    cached = await cache_get(cache_key)
    if cached:
        return {**cached, "_source": cached.get("_source", "cache")}

    rerouting_active = closure_detected or high_congestion
    rerouting_label = None
    alternate_note = None

    primary = await _call_ors(origin_lat, origin_lon, dest_lat, dest_lon)

    if primary:
        dist_km = primary["distance_km"]
        dur_h = primary["duration_h"]
        route_points = primary.get("route_points") or []
    else:
        straight_km = _haversine_km(origin_lat, origin_lon, dest_lat, dest_lon)
        dist_km = round(straight_km * 1.3, 1)
        dur_h = dist_km / AVG_TRUCK_SPEED_KMH
        route_points = _fallback_curve_points(origin_lat, origin_lon, dest_lat, dest_lon, bend=0.08)

    reroute_points: list[list[float]] = []

    if rerouting_active:
        waypoint_lat, waypoint_lon = _offset_midpoint(origin_lat, origin_lon, dest_lat, dest_lon)
        alternate = await _call_ors(
            origin_lat,
            origin_lon,
            dest_lat,
            dest_lon,
            via_points=[[waypoint_lon, waypoint_lat]],
        )
        if alternate:
            reroute_points = alternate.get("route_points") or []
            alt_dist_km = alternate["distance_km"]
            alt_dur_h = alternate["duration_h"]
            delta_h = round(alt_dur_h - dur_h, 1)
            delta_text = f"+{delta_h:.1f}h" if delta_h > 0 else "same ETA"
            if closure_detected:
                rerouting_label = "Rerouting active due to road closure"
            else:
                rerouting_label = "Rerouting active due to high congestion"
            alternate_note = (
                f"Reroute option: {alt_dist_km:.0f} km ({_format_duration(alt_dur_h)}, {delta_text} vs original)"
            )
        else:
            reroute_points = _fallback_curve_points(origin_lat, origin_lon, dest_lat, dest_lon, bend=0.25)
            rerouting_label = "Rerouting active"
            alternate_note = "Alternate route estimated from traffic simulation."

    result = {
        "route_distance_km": dist_km,
        "estimated_travel_time": _format_duration(dur_h),
        "alternate_route_note": alternate_note,
        "route_points": route_points,
        "reroute_route_points": reroute_points,
        "rerouting_active": rerouting_active,
        "rerouting_label": rerouting_label,
        "_source": "ors" if primary else "haversine",
    }
    await cache_set(cache_key, result, 86400)
    return result
