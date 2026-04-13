import asyncio

import httpx
from tenacity import RetryError, retry, retry_if_result, stop_after_attempt, wait_exponential

from app.config import get_settings
from app.services.cache import cache_get, cache_set
from app.utils.logger import logger

settings = get_settings()
BASE_URL = "https://api.gdeltproject.org/api/v2/doc/doc"

STRIKE_TERMS = ["strike", "walkout", "labor action", "port workers"]
BLOCKADE_TERMS = ["blockade", "blocked", "closure", "shutdown", "closed", "restricted passage"]
PIRACY_TERMS = ["piracy", "pirates", "hijack", "armed attack", "vessel seizure"]
TARIFF_TERMS = ["tariff", "sanction", "trade ban", "export restriction", "transit fee", "toll"]
INFRA_TERMS = ["infrastructure damage", "crane failure", "berth collapse", "fire at port"]
WAR_TERMS = ["missile attack", "drone strike", "naval conflict", "military escalation", "ceasefire", "bombing"]

HORMUZ_PORTS = {"QAHMD", "INNSA"}


def _score_articles(articles: list, terms: list[str]) -> int:
    count = 0
    if not articles:
        return 0

    for art in articles:
        title = (art.get("title") or "").lower()
        url = (art.get("url") or "").lower()
        if any(term in title or term in url for term in terms):
            count += 1
    return count


def is_429_error(result):
    return isinstance(result, dict) and result.get("_status") == 429


@retry(
    wait=wait_exponential(multiplier=1, min=2, max=10),
    stop=stop_after_attempt(3),
    retry=retry_if_result(is_429_error),
    reraise=True,
)
async def _attempt_fetch(params: dict):
    headers = {
        "User-Agent": "Mozilla/5.0",
        "Accept": "application/json",
    }

    async with httpx.AsyncClient(timeout=30.0, verify=False, follow_redirects=True) as client:
        resp = await client.get(BASE_URL, params=params, headers=headers)

        logger.info(
            "gdelt_http_response",
            status_code=resp.status_code,
            content_type=resp.headers.get("content-type"),
            url=str(resp.url),
        )

        if resp.status_code == 429:
            return {"_status": 429}

        resp.raise_for_status()

        raw_text = resp.text.strip()
        if not raw_text:
            raise ValueError("Empty response body from GDELT")

        try:
            return resp.json()
        except Exception:
            logger.warning(
                "gdelt_non_json_response",
                status_code=resp.status_code,
                body_preview=raw_text[:500],
            )
            raise ValueError(f"GDELT returned non-JSON response: {raw_text[:200]}")


HORMUZ_BOUNDS = {
    "lat_min": 25.0, "lat_max": 27.5,
    "lon_min": 55.5, "lon_max": 58.5,
}


def _is_in_hormuz(lat: float | None, lon: float | None) -> bool:
    """Return True if the given coordinates fall within the Strait of Hormuz bounding box."""
    if lat is None or lon is None:
        return False
    return (
        HORMUZ_BOUNDS["lat_min"] <= lat <= HORMUZ_BOUNDS["lat_max"]
        and HORMUZ_BOUNDS["lon_min"] <= lon <= HORMUZ_BOUNDS["lon_max"]
    )


async def fetch_news(
    destination_port: str,
    port_name: str,
    vessel_lat: float | None = None,
    vessel_lon: float | None = None,
) -> dict:
    cache_key = f"gdelt:{destination_port}"
    cached = await cache_get(cache_key)

    # Reuse any non-error cached result, including temporary mock fallback from rate limiting
    if cached and cached.get("_source") != "error":
        return {**cached, "_source": "cache"}

    clean_port_name = (port_name or "").strip()
    vessel_in_hormuz = _is_in_hormuz(vessel_lat, vessel_lon)
    is_hormuz_route = (
        destination_port in HORMUZ_PORTS
        or "hormuz" in clean_port_name.lower()
        or vessel_in_hormuz
    )

    if is_hormuz_route:
        query = (
        '("Strait of Hormuz" OR Hormuz OR "Gulf shipping" OR '
        '"maritime attack" OR "naval conflict" OR "tanker disruption" OR '
        '"missile attack")'
    )
    else:
        query = f'("{clean_port_name}" OR "{destination_port}" OR port OR shipping)'

    params = {
        "query": query,
        "mode": "artlist",
        "maxrecords": 10,
        "timespan": "72H",
        "format": "json",
    }

    try:
        logger.info(
            "gdelt_query_start",
            destination_port=destination_port,
            port_name=clean_port_name,
            query=query,
        )

        await asyncio.sleep(0.7)

        data = await _attempt_fetch(params)
        articles = data.get("articles") or []

        logger.info(
            "gdelt_query_result",
            destination_port=destination_port,
            port_name=clean_port_name,
            query=query,
            article_count=len(articles),
            status=data.get("_status", 200),
        )

        if data.get("_status") == 429 or not articles:
            fallback = {
                "strike_mentions": 0,
                "port_blockade_score": 0.0,
                "piracy_threat_level": 0.0,
                "war_risk_score": 0.85 if is_hormuz_route else 0.0,
                "conflict_threat_level": 0.75 if is_hormuz_route else 0.0,
                "tariff_change_flag": False,
                "infrastructure_damage": False,
                "_source": "mock",
                "_note": "No live GDELT articles returned or request was rate-limited",
                "_query": query,
            }
            logger.warning(
                "gdelt_fallback_no_articles",
                destination_port=destination_port,
                port_name=clean_port_name,
                query=query,
            )
            await cache_set(cache_key, fallback, 300)
            return fallback

        result = {
            "strike_mentions": _score_articles(articles, STRIKE_TERMS),
            "port_blockade_score": round(min(_score_articles(articles, BLOCKADE_TERMS) / 5, 1.0), 2),
            "piracy_threat_level": round(min(_score_articles(articles, PIRACY_TERMS) / 3, 1.0), 2),
            "war_risk_score": round(min(_score_articles(articles, WAR_TERMS) / 4, 1.0), 2),
            "conflict_threat_level": round(
                min(
                    (_score_articles(articles, WAR_TERMS) + _score_articles(articles, PIRACY_TERMS)) / 5,
                    1.0
                ),
                2
            ),
            "tariff_change_flag": _score_articles(articles, TARIFF_TERMS) > 0,
            "infrastructure_damage": _score_articles(articles, INFRA_TERMS) > 0,
            "_source": "live",
        }

        await cache_set(cache_key, result, settings.CACHE_TTL_NEWS)
        return result

    except RetryError:
        fallback = {
            "strike_mentions": 0,
            "port_blockade_score": 0.0,
            "piracy_threat_level": 0.0,
            "war_risk_score": 0.8 if is_hormuz_route else 0.0,
            "conflict_threat_level": 0.7 if is_hormuz_route else 0.0,
            "tariff_change_flag": False,
            "infrastructure_damage": False,
            "_source": "mock",
            "_note": "GDELT rate-limited (HTTP 429), fallback applied",
            "_query": query,
        }
        logger.warning(
            "gdelt_rate_limited",
            destination_port=destination_port,
            port_name=clean_port_name,
            query=query,
        )
        await cache_set(cache_key, fallback, 300)
        return fallback

    except Exception as e:
        fallback = {
            "strike_mentions": 0,
            "port_blockade_score": 0.0,
            "piracy_threat_level": 0.0,
            "war_risk_score": 0.8 if is_hormuz_route else 0.0,
            "conflict_threat_level": 0.7 if is_hormuz_route else 0.0,
            "tariff_change_flag": False,
            "infrastructure_damage": False,
            "_source": "mock",
            "_note": f"API failure fallback applied: {e}",
            "_query": query,
        }
        logger.warning(
            "gdelt_final_failure",
            destination_port=destination_port,
            port_name=clean_port_name,
            query=query,
            error=str(e),
        )
        await cache_set(cache_key, fallback, 300)
        return fallback