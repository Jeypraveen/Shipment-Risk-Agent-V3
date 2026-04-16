from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    APP_NAME: str = "Shipment Risk Agent"
    DEBUG: bool = False

    # Supabase
    SUPABASE_URL: str = ""
    SUPABASE_KEY: str = ""  # legacy fallback
    SUPABASE_ANON_KEY: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    supabase_service_role_key: str = ""  # legacy fallback

    # Frontend CORS
    FRONTEND_ORIGINS: str = "http://localhost:8080"

    SUPABASE_JWT_SECRET: str = ""

    PII_ENCRYPTION_KEY: str = ""
    DRAMATIQ_NAMESPACE: str = "shipment-risk-agent"

    # Redis
    REDIS_URL: str = "redis://localhost:6379"
    CACHE_TTL_WEATHER: int = 1800
    CACHE_TTL_DISASTERS: int = 600
    CACHE_TTL_NEWS: int = 3600
    CACHE_TTL_AIS: int = 300
    CACHE_TTL_FX: int = 3600
    CACHE_TTL_DB: int = 86400
    CACHE_TTL_CONGESTION: int = 900

    # Groq
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "llama-3.3-70b-versatile"

    # External signal APIs
    AISSTREAM_API_KEY: str = ""
    ORS_API_KEY: str = ""
    AVIATIONSTACK_API_KEY: str = ""
    TOMTOM_API_KEY: str = ""

    # ML
    MODEL_PATH: str = "ml/model.joblib"

    # Scoring thresholds
    HIGH_RISK_THRESHOLD: int = 70
    CRITICAL_RISK_THRESHOLD: int = 85

    model_config = {"env_file": ".env"}

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.FRONTEND_ORIGINS.split(",") if origin.strip()]

    @property
    def supabase_public_key(self) -> str:
        return self.SUPABASE_ANON_KEY or self.SUPABASE_KEY

    @property
    def supabase_admin_key(self) -> str:
        return (
            self.SUPABASE_SERVICE_ROLE_KEY
            or self.supabase_service_role_key
            or self.SUPABASE_KEY
        )


@lru_cache()
def get_settings() -> Settings:
    return Settings()