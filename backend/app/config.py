from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    APP_NAME: str = "Shipment Risk Agent"
    DEBUG: bool = False

    # Supabase (primary shipment data source)
    SUPABASE_URL: str = ""
    SUPABASE_KEY: str = ""
    supabase_service_role_key: str = ""

    # Redis
    REDIS_URL: str = "redis://localhost:6379"
    CACHE_TTL_WEATHER: int = 1800
    CACHE_TTL_DISASTERS: int = 600
    CACHE_TTL_NEWS: int = 3600
    CACHE_TTL_AIS: int = 300
    CACHE_TTL_FX: int = 3600
    CACHE_TTL_DB: int = 86400
    CACHE_TTL_CONGESTION: int = 900   # 15 min for congestion — fast-changing

    # Groq (LLM synthesis only — never scores)
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "llama-3.3-70b-versatile"

    # External signal APIs
    AISSTREAM_API_KEY: str = ""
    ORS_API_KEY: str = ""              # OpenRouteService — road routing & traffic
    AVIATIONSTACK_API_KEY: str = ""    # https://aviationstack.com/signup/free (100 req/month)

    # Congestion APIs (all free-tier)
    TOMTOM_API_KEY: str = ""           # https://developer.tomtom.com — 2500 req/day free
    # FAA NAS status is unauthenticated — no key needed for US airport congestion

    # ML
    MODEL_PATH: str = "ml/model.joblib"

    # Scoring thresholds
    HIGH_RISK_THRESHOLD: int = 70
    CRITICAL_RISK_THRESHOLD: int = 85

    model_config = {"env_file": ".env"}


@lru_cache()
def get_settings() -> Settings:
    return Settings()
