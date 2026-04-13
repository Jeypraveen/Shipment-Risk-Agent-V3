import httpx
import asyncio
from app.services.cache import cache_get, cache_set
from app.config import get_settings
from app.utils.logger import logger

settings = get_settings()
BASE_URL = "https://api.open-meteo.com/v1/forecast"

async def fetch_weather(lat: float, lon: float) -> dict:
    cache_key = f"weather:{lat:.2f}:{lon:.2f}"
    cached = await cache_get(cache_key)
    if cached:
        return {**cached, "_source": "cache"}

    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "windspeed_10m,precipitation,visibility,wave_height",
        "daily": "temperature_2m_max,precipitation_sum",
        "windspeed_unit": "kn",
        "forecast_days": 3,
        "timezone": "UTC",
    }

    try:
        # verify=False bypasses the Windows SSL certificate issue
        # timeout increased to 30.0 for stability
        async with httpx.AsyncClient(timeout=30.0, verify=False) as client:
            resp = await client.get(BASE_URL, params=params)
            resp.raise_for_status()
            raw = resp.json()

        hourly = raw.get("hourly", {})
        winds = hourly.get("windspeed_10m", [])
        waves = hourly.get("wave_height", [])
        precip = hourly.get("precipitation", [])
        vis = hourly.get("visibility", [])
        daily = raw.get("daily", {})
        temps = daily.get("temperature_2m_max", [])

        # Filter out None values to prevent max() / sum() crashes
        clean_winds = [v for v in winds if v is not None]
        clean_waves = [v for v in waves if v is not None]
        clean_precip = [v for v in precip if v is not None]
        clean_vis = [v for v in vis if v is not None]
        clean_temps = [t for t in temps if t is not None]

        result = {
            "max_wind_speed_knots": max(clean_winds) if clean_winds else 0,
            "wave_height_m": max(clean_waves) if clean_waves else 0,
            "precipitation_mm": round(sum(clean_precip), 1) if clean_precip else 0,
            "fog_probability": round(1 - (min(clean_vis) / 10000), 2) if clean_vis else 0.0,
            "heatwave": any(t > 40 for t in clean_temps),
            "_source": "live",
        }

        # Ensure fog_probability stays within 0.0 - 1.0
        result["fog_probability"] = max(0.0, min(1.0, result["fog_probability"]))

        await cache_set(cache_key, result, settings.CACHE_TTL_WEATHER)
        return result

    except Exception as e:
        logger.warning(f"Weather fetch error for {lat}, {lon}: {e}")
        return {
            "max_wind_speed_knots": 0, 
            "wave_height_m": 0,
            "precipitation_mm": 0, 
            "fog_probability": 0,
            "heatwave": False, 
            "_source": "mock", 
            "_error": str(e),
        }