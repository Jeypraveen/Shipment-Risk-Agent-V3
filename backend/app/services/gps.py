"""
GPS position simulation for road-mode shipments.
Replaces AIS for trucks: interpolates position along the straight-line path
between origin and destination based on carrier_reliability_index as a
progress proxy. Swap the interpolation logic for a real GPS webhook when
live truck telemetry is available.
"""

import math
import hashlib
from datetime import datetime, timezone
from typing import Optional

from app.models.schemas import TruckPosition, ShipmentData
from app.services.cache import cache_get, cache_set
from app.config import get_settings

settings = get_settings()
AVG_TRUCK_SPEED_KMH = 65.0


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    R = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi  = math.radians(lat2 - lat1)
    dlam  = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _bearing(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dlam = math.radians(lon2 - lon1)
    x = math.sin(dlam) * math.cos(phi2)
    y = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(dlam)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


def _interpolate(lat1: float, lon1: float, lat2: float, lon2: float, frac: float):
    """Linear interpolation along great-circle path."""
    lat = lat1 + (lat2 - lat1) * frac
    lon = lon1 + (lon2 - lon1) * frac
    return round(lat, 4), round(lon, 4)


async def get_truck_position(shipment: ShipmentData) -> Optional[dict]:
    if shipment.origin_lat is None or shipment.origin_lon is None:
        return None

    cache_key = f"gps:{shipment.shipment_id}"
    cached = await cache_get(cache_key)
    if cached:
        return {**cached, "_source": "cache"}

    origin_lat  = shipment.origin_lat
    origin_lon  = shipment.origin_lon
    dest_lat    = shipment.destination_lat
    dest_lon    = shipment.destination_lon

    total_km = _haversine_km(origin_lat, origin_lon, dest_lat, dest_lon)
    # Road distance ~30% longer than straight line
    road_km = round(total_km * 1.3, 1)

    # Simulate progress: seed on shipment_id for repeatability in tests
    seed_pct = (int(hashlib.md5(shipment.shipment_id.encode()).hexdigest(), 16) % 80) / 100
    progress = max(0.05, min(seed_pct, 0.95))

    cur_lat, cur_lon = _interpolate(origin_lat, origin_lon, dest_lat, dest_lon, progress)
    dist_remaining   = round(road_km * (1 - progress), 1)
    eta_hours        = dist_remaining / AVG_TRUCK_SPEED_KMH
    heading          = _bearing(cur_lat, cur_lon, dest_lat, dest_lon)

    result = {
        "lat":                  cur_lat,
        "lon":                  cur_lon,
        "speed_kmh":            AVG_TRUCK_SPEED_KMH,
        "heading":              round(heading, 1),
        "distance_to_dest_km":  dist_remaining,
        "estimated_arrival":    f"{int(eta_hours)}h {int((eta_hours % 1) * 60)}m",
        "road_distance_km":     road_km,
        "_source": "mock",
    }

    await cache_set(cache_key, result, settings.CACHE_TTL_AIS)
    return result
