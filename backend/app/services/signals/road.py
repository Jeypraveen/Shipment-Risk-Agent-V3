"""
Road signal fetchers — GDELT news for road events + weather.
Traffic/congestion is now handled by congestion_road.py (TomTom/ORS).
This module remains for road closure and accident intelligence from GDELT.
"""

import json

import httpx
from tenacity import retry, wait_exponential, stop_after_attempt

from app.services.cache import cache_get, cache_set
from app.services.signals.weather import fetch_weather
from app.config import get_settings
from app.utils.logger import logger

settings = get_settings()
GDELT_URL = "https://api.gdeltproject.org/api/v2/doc/doc"

CLOSURE_TERMS  = ["road closure", "highway closed", "route blocked", "border closed", "bridge closed"]
ACCIDENT_TERMS = ["road accident", "truck accident", "highway accident", "fatal crash", "pile-up", "motorway collision"]


def _count_matches(articles: list, terms: list[str]) -> int:
    if not articles:
        return 0
    count = 0
    for art in articles:
        title = (art.get("title") or "").lower()
        if any(t in title for t in terms):
            count += 1
    return count


def _build_query(origin_name: str, dest_name: str) -> str:
    origin = (origin_name or "").strip()
    dest = (dest_name or "").strip()
    # Quote location names to reduce noisy matches and explicitly bias toward road disruption terms.
    return f'"{origin}" "{dest}" (road OR highway OR truck OR traffic OR accident OR closure)'


@retry(wait=wait_exponential(multiplier=2, min=4, max=12), stop=stop_after_attempt(3))
async def _gdelt_search(query: str, timespan: str = "48H") -> list:
    params = {
        "query":      query,
        "mode":       "artlist",
        "maxrecords": 20,
        "timespan":   timespan,
        "sort":       "DateDesc",
        "format":     "json",
    }
    headers = {
        "User-Agent": "Mozilla/5.0",
        "Accept": "application/json,text/plain,*/*",
    }

    async with httpx.AsyncClient(timeout=20.0, verify=False, follow_redirects=True) as client:
        try:
            resp = await client.get(GDELT_URL, params=params, headers=headers)
            logger.info(
                "gdelt_road_http_response",
                status_code=resp.status_code,
                content_type=resp.headers.get("content-type"),
                url=str(resp.url),
            )
            if resp.status_code == 429:
                raise httpx.HTTPStatusError("429 Too Many Requests", request=resp.request, response=resp)
            resp.raise_for_status()

            raw_text = resp.text.strip()
            if not raw_text:
                logger.warning("gdelt_road_empty_response", query=query)
                return []

            try:
                data = resp.json()
            except json.JSONDecodeError:
                if raw_text.startswith("{") or raw_text.startswith("["):
                    data = json.loads(raw_text)
                else:
                    logger.warning(
                        "gdelt_road_non_json_response",
                        query=query,
                        body_preview=raw_text[:300],
                    )
                    return []

            articles = data.get("articles") or []
            if not isinstance(articles, list):
                logger.warning("gdelt_road_unexpected_payload", query=query, payload_type=type(articles).__name__)
                return []
            return articles
        except httpx.HTTPStatusError as e:
            body_preview = ""
            if getattr(e, "response", None) is not None:
                try:
                    body_preview = (e.response.text or "")[:300]
                except Exception:
                    body_preview = ""
            logger.warning(
                "gdelt_road_http_error",
                query=query,
                status_code=getattr(getattr(e, "response", None), "status_code", None),
                body_preview=body_preview,
            )
            return []
        except Exception as e:
            logger.warning("gdelt_road_search_error", query=query, error=str(e))
            return []


async def fetch_road_events(origin_name: str, dest_name: str) -> dict:
    cache_key = f"road_events:{origin_name}:{dest_name}"
    cached = await cache_get(cache_key)
    if cached:
        return {**cached, "_source": "cache"}

    articles = await _gdelt_search(_build_query(origin_name, dest_name))
    closure_hits  = _count_matches(articles, CLOSURE_TERMS)
    accident_hits = _count_matches(articles, ACCIDENT_TERMS)

    result = {
        "road_closure_detected": closure_hits > 0,
        "road_block_risk_score": round(min(closure_hits  / 3, 1.0) * 100, 1),
        "closure_mentions":      closure_hits,
        "accident_mentions":     accident_hits,
        "accident_risk_score":   round(min(accident_hits / 4, 1.0) * 100, 1),
        "_source": "live" if articles else "mock",
    }

    await cache_set(cache_key, result, settings.CACHE_TTL_NEWS)
    return result


async def fetch_road_weather(lat: float, lon: float) -> dict:
    raw      = await fetch_weather(lat, lon)
    wind_kmh = round(raw.get("max_wind_speed_knots", 0) * 1.852, 1)
    precip   = raw.get("precipitation_mm", 0)
    ice_risk = raw.get("fog_probability", 0) > 0.5 and precip > 5

    return {
        "max_wind_speed_kmh": wind_kmh,
        "precipitation_mm":   precip,
        "fog_probability":    raw.get("fog_probability", 0),
        "ice_risk":           ice_risk,
        "heatwave":           raw.get("heatwave", False),
        "_source":            raw.get("_source", "unknown"),
    }