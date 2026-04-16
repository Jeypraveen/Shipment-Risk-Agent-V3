from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core.auth import CurrentUser
from app.core.rbac import require_authenticated_user

router = APIRouter(tags=["auth"])


class AuthMeResponse(BaseModel):
    id: str
    email: Optional[str] = None
    role: str
    full_name: Optional[str] = None


@router.get("/me", response_model=AuthMeResponse)
async def get_me(
    user: CurrentUser = Depends(require_authenticated_user),
) -> AuthMeResponse:
    return AuthMeResponse(
        id=user.id,
        email=user.email,
        role=user.role,
        full_name=user.full_name,
    )   