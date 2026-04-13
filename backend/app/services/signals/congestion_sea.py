"""
Sea / port congestion intelligence module.
Primary: AISStream WebSocket — infer congestion from vessel behaviour near destination port.
Fallback: Deterministic seed-based mock (same port always same pattern, stable for demos).

Signals produced:
  - waiting_vessels_count:   vessels within anchorage radius at low speed / anchored
  - low_speed_density:       fraction of vessels in area moving < anchor threshold
  - inferred_berth_wait_h:   estimated wait time from density
  - port_congestion_level:   normalized 0–1
  - data_source:             "aisstream_live" | "mock"

Design: does NOT rely on paid APIs. AISStream free tier = 1 connection, full global feed.
If AISStream key is absent or connection fails → falls back cleanly.
"""

import asyncio
import json
import math
from datetime import datetime, timezone
from typing import Optional

from app.services.cache import cache_get, cache_set
from app.config import get_settings
from app.utils.logger import logger

settings = get_settings()

# Vessel behaviour thresholds
ANCHOR_SPEED_KN = 1.5         # vessels ≤ this speed are considered anchored/waiting
ANCHORAGE_RADIUS_NM = 15.0   # radius around port to look for waiting vessels
AIS_SAMPLE_SECONDS = 10      # how long to collect AIS messages (free tier — keep short)
AIS_WS_URL = "wss://stream.aisstream.io/v0/stream"


def _haversine_nm(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    R = 3440.065
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _mock_port_congestion(port_lat: float, port_lon: float) -> dict:
    """
    Deterministic seed mock — same port always same congestion baseline.
    Varies slightly by hour to simulate shift patterns.
    """
    hour = datetime.now(timezone.utc).hour
    seed = int(abs(port_lat * 100 + port_lon * 100)) % 20
    base_vessels = 4 + seed
    # Port operations slow down at night
    time_factor = 1.2 if hour in range(6, 22) else 0.6
    waiting_vessels = max(1, round(base_vessels * time_factor))
    wait_h = round(4.0 + (seed * 0.4), 1)

    # Congestion level from waiting vessels
    if waiting_vessels >= 30:
        level = 0.85
    elif waiting_vessels >= 20:
        level = 0.65
    elif waiting_vessels >= 10:
        level = 0.45
    elif waiting_vessels >= 5:
        level = 0.25
    else:
        level = 0.10

    return {
        "waiting_vessels_count": waiting_vessels,
        "low_speed_density": round(level, 2),
        "inferred_berth_wait_h": wait_h,
        "port_congestion_level": round(level, 2),
        "anchorage_radius_nm": ANCHORAGE_RADIUS_NM,
        "data_source": "mock",
        "_source": "mock",
        "live_attempted": False,
        "fallback_reason": "AISStream key not configured or connection failed",
    }


async def _fetch_ais_port_congestion(
    port_lat: float,
    port_lon: float,
) -> Optional[dict]:
    """
    Connect to AISStream WebSocket, collect position messages for AIS_SAMPLE_SECONDS,
    count vessels within ANCHORAGE_RADIUS_NM that are moving ≤ ANCHOR_SPEED_KN.
    Returns parsed congestion dict or None on failure.
    """
    if not settings.AISSTREAM_API_KEY:
        return None

    try:
        import websockets

        # Bounding box: port ± ~0.3° (≈ 18 NM radius)
        delta = 0.3
        bbox = [
            [port_lat - delta, port_lon - delta],
            [port_lat + delta, port_lon + delta],
        ]

        subscribe_msg = json.dumps({
            "APIKey": settings.AISSTREAM_API_KEY,
            "BoundingBoxes": [bbox],
            "FilterMessageTypes": ["PositionReport"],
        })

        vessels_seen: dict[str, dict] = {}
        deadline = asyncio.get_event_loop().time() + AIS_SAMPLE_SECONDS

        async with websockets.connect(
            AIS_WS_URL, ping_interval=5, close_timeout=5
        ) as ws:
            await ws.send(subscribe_msg)

            while asyncio.get_event_loop().time() < deadline:
                try:
                    msg_raw = await asyncio.wait_for(ws.recv(), timeout=3.0)
                    msg = json.loads(msg_raw)
                    meta = msg.get("MetaData", {})
                    pr = msg.get("Message", {}).get("PositionReport", {})

                    mmsi = str(meta.get("MMSI", ""))
                    lat = pr.get("Latitude") or meta.get("latitude_dd")
                    lon = pr.get("Longitude") or meta.get("longitude_dd")
                    sog = pr.get("Sog", 99)  # speed over ground

                    if mmsi and lat is not None and lon is not None:
                        dist = _haversine_nm(port_lat, port_lon, float(lat), float(lon))
                        if dist <= ANCHORAGE_RADIUS_NM:
                            vessels_seen[mmsi] = {
                                "lat": lat, "lon": lon, "sog": sog, "dist_nm": dist
                            }
                except asyncio.TimeoutError:
                    break
                except Exception:
                    break

        if not vessels_seen:
            return None

        total = len(vessels_seen)
        waiting = sum(1 for v in vessels_seen.values() if v["sog"] <= ANCHOR_SPEED_KN)
        low_speed_density = round(waiting / total, 2) if total > 0 else 0.0

        # Infer berth wait from density
        wait_h = round(2.0 + (waiting * 0.5), 1)

        # Congestion level
        if waiting >= 30:
            level = 0.90
        elif waiting >= 20:
            level = 0.70
        elif waiting >= 10:
            level = 0.50
        elif waiting >= 5:
            level = 0.30
        else:
            level = max(low_speed_density, 0.10)

        logger.info(
            f"AISStream port congestion: {waiting}/{total} vessels waiting "
            f"within {ANCHORAGE_RADIUS_NM}nm of ({port_lat:.2f},{port_lon:.2f})"
        )

        return {
            "waiting_vessels_count": waiting,
            "low_speed_density": low_speed_density,
            "inferred_berth_wait_h": wait_h,
            "port_congestion_level": round(level, 2),
            "anchorage_radius_nm": ANCHORAGE_RADIUS_NM,
            "total_vessels_in_area": total,
            "data_source": "aisstream_live",
            "_source": "live",
            "live_attempted": True,
            "fallback_reason": None,
        }

    except Exception as e:
        logger.warning(f"AISStream port congestion failed: {e}")
        return None


async def fetch_sea_port_congestion(
    port_lat: float,
    port_lon: float,
    port_code: str = "",
) -> dict:
    """
    Main entry point: fetch sea port congestion.
    Priority: AISStream live → mock
    """
    cache_key = f"sea_congestion:{port_lat:.2f}:{port_lon:.2f}"
    cached = await cache_get(cache_key)
    if cached:
        return {**cached, "_source": "cache"}

    result: Optional[dict] = None

    if settings.AISSTREAM_API_KEY:
        result = await _fetch_ais_port_congestion(port_lat, port_lon)

    if result is None:
        result = _mock_port_congestion(port_lat, port_lon)

    await cache_set(cache_key, result, settings.CACHE_TTL_CONGESTION)
    return result
