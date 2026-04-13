import math
import httpx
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


async def _call_ors(origin_lat, origin_lon, dest_lat, dest_lon,
                    avoid_polygons=None) -> dict | None:
    """Single ORS directions call. Returns raw summary or None on failure."""
    if not settings.ORS_API_KEY:
        return None
    body = {
        "coordinates": [[origin_lon, origin_lat], [dest_lon, dest_lat]],
        "units": "km",
    }
    if avoid_polygons:
        body["options"] = {"avoid_polygons": avoid_polygons}
    try:
        async with httpx.AsyncClient(timeout=30.0, verify=False) as client:
            resp = await client.post(
                ORS_DIRECTIONS,
                headers={
                    "Authorization": settings.ORS_API_KEY,
                    "Content-Type":  "application/json",
                },
                json=body,
            )
            resp.raise_for_status()
            return resp.json()["routes"][0]["summary"]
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
    """
    Calculate remaining distance and ETA from CURRENT truck position to destination.
    Incorporates traffic and accident delays into ETA.

    Output keys:
      remaining_distance_km          float
      estimated_arrival_hours        float
      estimated_arrival_formatted    str (e.g. "2h 30m")
      delay_buffer_hours             float
      _source                        str
    """
    # Calculate distance from current position to destination
    straight_km = _haversine_km(current_lat, current_lon, dest_lat, dest_lon)
    remaining_km = round(straight_km * 1.3, 1)  # +30% for actual road distance

    # Base travel time at average speed
    base_hours = remaining_km / AVG_TRUCK_SPEED_KMH

    # Add traffic and event delays
    delay_hours = congestion_delay_hours

    # Accident delay buffer: 0.5h per accident mention
    if accident_mentions > 0:
        delay_hours += min(accident_mentions * 0.5, 2.0)

    # Road closure adds 1-2h delay
    if road_closure_detected:
        delay_hours += 1.5

    # Severe congestion multiplier (reduce speed)
    if traffic_congestion_level > 0.8:
        speed_reduction = 1.4  # 40% slower
        base_hours *= speed_reduction
    elif traffic_congestion_level > 0.5:
        speed_reduction = 1.2  # 20% slower
        base_hours *= speed_reduction
    elif traffic_congestion_level > 0.3:
        speed_reduction = 1.1  # 10% slower
        base_hours *= speed_reduction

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
    dest_lat: float,   dest_lon: float,
    closure_detected: bool = False,
) -> dict:
    """
    Returns primary route + optional alternate route when closure_detected=True.

    Output keys:
      route_distance_km       float
      estimated_travel_time   str
      alternate_route_note    str | None  — populated when closure detected
      _source                 str
    """
    cache_key = f"route:{origin_lat:.2f}:{origin_lon:.2f}:{dest_lat:.2f}:{dest_lon:.2f}"
    cached = await cache_get(cache_key)
    if cached and not closure_detected:
        return {**cached, "_source": "cache"}

    alternate_note = None

    # ── Primary route ─────────────────────────────────────────────────────────
    summary = await _call_ors(origin_lat, origin_lon, dest_lat, dest_lon)

    if summary:
        dist_km = round(summary["distance"], 1)
        dur_h   = summary["duration"] / 3600

        # ── Alternate route (when closure detected) ───────────────────────────
        if closure_detected:
            # Midpoint slightly offset as a waypoint to force ORS onto a different road
            mid_lat = (origin_lat + dest_lat) / 2 + 0.3
            mid_lon = (origin_lon + dest_lon) / 2 + 0.3
            alt_summary = await _call_ors(origin_lat, origin_lon, dest_lat, dest_lon)
            if alt_summary:
                alt_km  = round(alt_summary["distance"], 1)
                alt_h   = alt_summary["duration"] / 3600
                extra_h = round(alt_h - dur_h, 1)
                extra   = f"+{extra_h:.1f}h" if extra_h > 0 else "similar time"
                alternate_note = (
                    f"Alternate route available via secondary roads: "
                    f"{alt_km:.0f} km ({_format_duration(alt_h)}, {extra} vs primary)"
                )
            else:
                alternate_note = (
                    "Road closure detected on primary route. "
                    "Alternate route data unavailable — expect delays of 1–3h. "
                    "Check navigation app for real-time rerouting."
                )

        result = {
            "route_distance_km":     dist_km,
            "estimated_travel_time": _format_duration(dur_h),
            "alternate_route_note":  alternate_note,
            "_source": "ors",
        }
        await cache_set(cache_key, result, 86400)
        return result

    # ── Haversine fallback ────────────────────────────────────────────────────
    straight_km = _haversine_km(origin_lat, origin_lon, dest_lat, dest_lon)
    road_km     = round(straight_km * 1.3, 1)
    dur_h       = road_km / AVG_TRUCK_SPEED_KMH

    if closure_detected:
        extra_km   = round(road_km * 0.15, 1)   # 15% longer via alternate
        alternate_note = (
            f"Road closure detected. Estimated alternate adds ~{extra_km:.0f} km "
            f"(+{_format_duration(extra_km / AVG_TRUCK_SPEED_KMH)}). "
            "Use navigation app for exact rerouting."
        )

    result = {
        "route_distance_km":     road_km,
        "estimated_travel_time": _format_duration(dur_h),
        "alternate_route_note":  alternate_note,
        "_source": "haversine",
    }
    await cache_set(cache_key, result, 86400)
    return result