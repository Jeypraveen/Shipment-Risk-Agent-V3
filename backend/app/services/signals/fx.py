import httpx
from app.services.cache import cache_get, cache_set
from app.config import get_settings
from app.utils.logger import logger

settings = get_settings()

# 2026 UPDATE: Frankfurter now strictly requires /v1/ or /v2/ in the path
BASE_URL = "https://api.frankfurter.dev/v1/latest"

async def fetch_fx(base: str = "USD") -> dict:
    cache_key = f"fx_rates:{base}"
    cached = await cache_get(cache_key)
    if cached:
        return {**cached, "_source": "cache"}

    params = {"base": base}
    
    try:
        # verify=False is still needed for your Windows environment
        async with httpx.AsyncClient(timeout=30.0, verify=False) as client:
            resp = await client.get(BASE_URL, params=params)
            
            # Log the status for debugging
            if resp.status_code != 200:
                logger.warning(f"FX API returned status {resp.status_code}")
                
            resp.raise_for_status()
            data = resp.json()

            result = {
                "rates": data.get("rates", {}),
                "date": data.get("date"),
                "base": base,
                "bunker_fuel_index": 1.05, # Default risk multiplier
                "_source": "live"
            }

            await cache_set(cache_key, result, 3600) # 1-hour cache
            return result

    except Exception as e:
        logger.error(f"FX/Frankfurter fetch error: {e}")
        # Return fallback rates so the Risk Engine doesn't crash
        return {
            "rates": {"INR": 83.5, "EUR": 0.92, "AED": 3.67},
            "bunker_fuel_index": 1.0,
            "_source": "error",
            "_error": str(e)
        }