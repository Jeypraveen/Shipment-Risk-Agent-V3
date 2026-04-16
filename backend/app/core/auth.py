from functools import lru_cache
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from supabase import Client, create_client

from app.config import get_settings
from app.utils.logger import logger

settings = get_settings()
bearer_scheme = HTTPBearer(auto_error=False)


class CurrentUser(BaseModel):
    id: str
    email: Optional[str] = None
    role: str = "general_user"
    full_name: Optional[str] = None


@lru_cache()
def get_auth_client() -> Client:
    if not settings.SUPABASE_URL or not settings.supabase_admin_key:
        raise RuntimeError("Supabase auth client is not configured")

    return create_client(settings.SUPABASE_URL, settings.supabase_admin_key)


def _extract_value(obj, key: str):
    if obj is None:
        return None
    if isinstance(obj, dict):
        return obj.get(key)
    return getattr(obj, key, None)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> CurrentUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": "AUTH_REQUIRED", "detail": "Missing bearer token."},
        )

    token = credentials.credentials

    try:
        client = get_auth_client()
        auth_response = client.auth.get_user(token)
        user = _extract_value(auth_response, "user")

        if not user:
            raise ValueError("No user returned from Supabase Auth")

        user_id = _extract_value(user, "id")
        email = _extract_value(user, "email")

        if not user_id:
            raise ValueError("User id missing in Supabase Auth response")

        profile_result = (
            client.table("profiles")
            .select("role, full_name, email")
            .eq("id", user_id)
            .single()
            .execute()
        )

        profile = profile_result.data or {}

        return CurrentUser(
            id=user_id,
            email=profile.get("email") or email,
            role=profile.get("role") or "general_user",
            full_name=profile.get("full_name"),
        )

    except HTTPException:
        raise
    except Exception as exc:
        logger.warning("auth_token_validation_failed", error=str(exc))
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": "INVALID_TOKEN", "detail": "Invalid or expired access token."},
        )