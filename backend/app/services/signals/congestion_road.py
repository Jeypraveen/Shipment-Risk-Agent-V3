"""
Road congestion intelligence module.
Primary source: TomTom Traffic API (free tier — 2500 req/day)
  https://developer.tomtom.com/traffic-api/documentation/traffic-flow/flow-segment-data
Fallback 1: ORS travel-time inflation vs baseline
Fallback 2: Deterministic time-of-day mock

Produces structured CongestionRoadResult consumed by road_scorer.py.
"""

import hashlib
import httpx
from datetime import datetime, timezone
from typing import Optional

from app.services.cache import cache_get, cache_set
from app.services.road_routing import _call_ors, AVG_TRUCK_SPEED_KMH
from app.config import get_settings
from app.utils.logger import logger

settings = get_settings()

# TomTom flow segment — /traffic/services/4/flowSegmentData/absolute/10/json
TOMTOM_FLOW_URL = "https://api.tomtom.com/traffic/services/4/flowSegmentData/absolute/10/json"
# TomTom incidents — /traffic/services/5/incidentDetails
TOMTOM_INCIDENTS_URL = "https://api.tomtom.com/traffic/services/5/incidentDetails"


def _time_of_day_factor() -> float:
    """Rush-hour aware multiplier for mock congestion baseline."""
    hour = datetime.now(timezone.utc).hour
    if hour in range(7, 10) or hour in range(17, 20):
        return 1.0
    elif hour in range(10, 17):
        return 0.65
    elif hour in range(20, 23):
        return 0.4
    else:
        return 0.2


def _mock_congestion(origin: str, destination: str) -> dict:
    """Deterministic seed-based mock — same route always same baseline, varies by time."""
    seed = int(hashlib.md5(f"{origin}:{destination}".encode()).hexdigest(), 16) % 100
    base = seed / 100
    level = round(min(base * _time_of_day_factor(), 1.0), 2)
    delay = round(level * 4.0, 1)
    risk_score = round(level * 60, 1)
    return {
        "traffic_congestion_level": level,
        "congestion_delay_hours": delay,
        "traffic_risk_score": risk_score,
        "travel_time_ratio": round(1.0 + level, 2),
        "incident_count": int(level * 3),
        "data_source": "mock_time_of_day",
        "_source": "mock",
    }


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(value, high))


def _build_bbox_variants(
    bbox_min_lat: float,
    bbox_min_lon: float,
    bbox_max_lat: float,
    bbox_max_lon: float,
) -> list[str]:
    """
    Build a permissive route bbox first, then smaller fallback bboxes.
    TomTom incident calls can reject overly large route boxes; the fallback keeps
    the query live by narrowing around the route midpoint.
    """
    full = f"{bbox_min_lon},{bbox_min_lat},{bbox_max_lon},{bbox_max_lat}"

    mid_lat = (bbox_min_lat + bbox_max_lat) / 2
    mid_lon = (bbox_min_lon + bbox_max_lon) / 2
    lat_span = bbox_max_lat - bbox_min_lat
    lon_span = bbox_max_lon - bbox_min_lon

    # First retry: cap to a moderate corridor-sized viewport.
    capped_half_lat = _clamp(lat_span / 2, 0.35, 3.0)
    capped_half_lon = _clamp(lon_span / 2, 0.35, 3.0)
    capped = (
        f"{mid_lon - capped_half_lon},{mid_lat - capped_half_lat},"
        f"{mid_lon + capped_half_lon},{mid_lat + capped_half_lat}"
    )

    # Final retry: tight viewport around the route midpoint.
    tight_half_lat = 0.75
    tight_half_lon = 0.75
    tight = (
        f"{mid_lon - tight_half_lon},{mid_lat - tight_half_lat},"
        f"{mid_lon + tight_half_lon},{mid_lat + tight_half_lat}"
    )

    # De-duplicate in case the route is already small.
    variants = []
    for bbox in (full, capped, tight):
        if bbox not in variants:
            variants.append(bbox)
    return variants


async def _fetch_tomtom_flow(
    point_lat: float,
    point_lon: float,
) -> Optional[dict]:
    """
    TomTom Flow Segment API — returns current speed vs free-flow speed
    for the road segment at (point_lat, point_lon).
    Free tier: 2500 req/day. We call once per unique route corridor.
    """
    if not settings.TOMTOM_API_KEY:
        return None

    params = {
        "key": settings.TOMTOM_API_KEY,
        "point": f"{point_lat},{point_lon}",
        "unit": "KMPH",
        "openLr": "false",
    }
    try:
        async with httpx.AsyncClient(timeout=10.0, verify=False) as client:
            resp = await client.get(TOMTOM_FLOW_URL, params=params)
            if resp.status_code == 200:
                data = resp.json()
                fd = data.get("flowSegmentData", {})
                current_speed = fd.get("currentSpeed", 0)
                free_flow_speed = fd.get("freeFlowSpeed", 1) or 1
                current_travel_time = fd.get("currentTravelTime", 0)
                free_flow_travel_time = fd.get("freeFlowTravelTime", 1) or 1
                confidence = fd.get("confidence", 0.5)

                ratio = current_travel_time / free_flow_travel_time if free_flow_travel_time > 0 else 1.0
                speed_ratio = current_speed / free_flow_speed if free_flow_speed > 0 else 1.0

                # Congestion level 0–1: 1.0 = gridlock, 0 = free flow
                congestion_level = round(max(0.0, min(1.0 - speed_ratio, 1.0)), 2)
                delay_hours = round(max((current_travel_time - free_flow_travel_time) / 3600, 0), 2)

                return {
                    "traffic_congestion_level": congestion_level,
                    "congestion_delay_hours": delay_hours,
                    "travel_time_ratio": round(ratio, 2),
                    "current_speed_kmh": current_speed,
                    "free_flow_speed_kmh": free_flow_speed,
                    "confidence": confidence,
                    "data_source": "tomtom_flow",
                    "_source": "live",
                }
            else:
                logger.warning("tomtom_flow_non_200", status_code=resp.status_code, body_preview=(resp.text or "")[:300])
                return None
    except Exception as e:
        logger.warning("tomtom_flow_fetch_error", error=str(e))
        return None


async def _fetch_tomtom_incidents(
    bbox_min_lat: float,
    bbox_min_lon: float,
    bbox_max_lat: float,
    bbox_max_lon: float,
) -> int:
    """
    TomTom Incident Details API — count incidents in a bounding box.
    Returns incident count (0 if unavailable).

    The v5 endpoint accepts numeric or descriptive category filters, but some
    wide route bboxes can return 400. We therefore try the full route box first,
    then progressively smaller viewport retries with a simpler query shape.
    """
    if not settings.TOMTOM_API_KEY:
        return 0

    headers = {
        "Accept": "application/json",
        "Accept-Encoding": "gzip",
    }
    field_variants = [
        "{incidents{type,geometry{type,coordinates},properties{iconCategory,magnitudeOfDelay,delay}}}",
        "{incidents{type,geometry{type,coordinates},properties{iconCategory}}}",
    ]
    bbox_variants = _build_bbox_variants(bbox_min_lat, bbox_min_lon, bbox_max_lat, bbox_max_lon)

    async with httpx.AsyncClient(timeout=12.0, verify=False, follow_redirects=True) as client:
        for bbox in bbox_variants:
            for idx, fields in enumerate(field_variants):
                params = {
                    "key": settings.TOMTOM_API_KEY,
                    "bbox": bbox,
                    "fields": fields,
                    "language": "en-US",
                    "timeValidityFilter": "present",
                }
                # Keep the first attempt selective, then relax the filter on retries.
                if idx == 0:
                    params["categoryFilter"] = "1,6,7,8,9,14"

                try:
                    resp = await client.get(TOMTOM_INCIDENTS_URL, params=params, headers=headers)
                    if resp.status_code == 200:
                        data = resp.json()
                        incidents = data.get("incidents") or []
                        if isinstance(incidents, dict):
                            incidents = incidents.get("features") or incidents.get("incidents") or []
                        if not isinstance(incidents, list):
                            logger.warning("tomtom_incidents_unexpected_payload", payload_type=type(incidents).__name__)
                            return 0
                        return len(incidents)

                    logger.warning(
                        "tomtom_incidents_non_200",
                        status_code=resp.status_code,
                        bbox=bbox,
                        used_category_filter="categoryFilter" in params,
                        body_preview=(resp.text or "")[:300],
                    )
                except Exception as e:
                    logger.warning("tomtom_incidents_fetch_error", bbox=bbox, error=str(e))

    return 0


def _ors_to_congestion(
    route_duration_sec: float,
    route_distance_km: float,
) -> dict:
    """Convert ORS route summary into congestion signals."""
    baseline_sec = (route_distance_km / AVG_TRUCK_SPEED_KMH) * 3600
    ratio = route_duration_sec / baseline_sec if baseline_sec > 0 else 1.0
    congestion_level = round(max(0.0, min((ratio - 1.0) * 0.7, 1.0)), 2)
    delay_hours = round(max((route_duration_sec - baseline_sec) / 3600, 0), 2)
    return {
        "traffic_congestion_level": max(congestion_level, 0.05),
        "congestion_delay_hours": delay_hours,
        "travel_time_ratio": round(ratio, 2),
        "incident_count": 0,
        "data_source": "ors_travel_time",
        "_source": "ors",
    }


async def fetch_road_congestion(
    origin_name: str,
    dest_name: str,
    origin_lat: float,
    origin_lon: float,
    dest_lat: float,
    dest_lon: float,
) -> dict:
    """
    Main entry point: fetch road congestion for a route.
    Priority: TomTom → ORS → Mock
    Result includes: traffic_congestion_level, congestion_delay_hours,
                     travel_time_ratio, incident_count, traffic_risk_score, data_source
    """
    hour = datetime.now(timezone.utc).hour
    cache_key = f"road_congestion:{origin_name}:{dest_name}:{hour}"
    cached = await cache_get(cache_key)
    if cached:
        return {**cached, "_source": "cache"}

    result: Optional[dict] = None

    # ── 1. TomTom — use midpoint of route as the flow query point ────────────
    if settings.TOMTOM_API_KEY:
        mid_lat = (origin_lat + dest_lat) / 2
        mid_lon = (origin_lon + dest_lon) / 2

        flow = await _fetch_tomtom_flow(mid_lat, mid_lon)
        if flow:
            # Add incident count on route bounding box
            min_lat = min(origin_lat, dest_lat) - 0.5
            max_lat = max(origin_lat, dest_lat) + 0.5
            min_lon = min(origin_lon, dest_lon) - 0.5
            max_lon = max(origin_lon, dest_lon) + 0.5
            incident_count = await _fetch_tomtom_incidents(min_lat, min_lon, max_lat, max_lon)

            flow["incident_count"] = incident_count
            # Boost congestion risk if there are incidents on route
            incident_boost = min(incident_count * 0.05, 0.2)
            flow["traffic_congestion_level"] = min(
                flow["traffic_congestion_level"] + incident_boost, 1.0
            )
            flow["traffic_risk_score"] = round(flow["traffic_congestion_level"] * 100, 1)
            result = flow
            logger.info(
                "tomtom_congestion_summary",
                route=f"{origin_name}→{dest_name}",
                level_pct=round(flow["traffic_congestion_level"] * 100, 1),
                incidents=incident_count,
            )

    # ── 2. ORS travel-time inflation ─────────────────────────────────────────
    if result is None and settings.ORS_API_KEY:
        ors_summary = await _call_ors(origin_lat, origin_lon, dest_lat, dest_lon)
        if ors_summary:
            result = _ors_to_congestion(ors_summary["duration"], ors_summary["distance"])
            result["incident_count"] = 0
            result["traffic_risk_score"] = round(result["traffic_congestion_level"] * 100, 1)
            logger.info(f"ORS congestion for {origin_name}→{dest_name}: "
                        f"ratio={result['travel_time_ratio']:.2f}")

    # ── 3. Deterministic mock ─────────────────────────────────────────────────
    if result is None:
        result = _mock_congestion(origin_name, dest_name)

    await cache_set(cache_key, result, settings.CACHE_TTL_CONGESTION)
    return result