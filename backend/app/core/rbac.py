from fastapi import Depends, HTTPException, status

from app.core.auth import CurrentUser, get_current_user


async def require_authenticated_user(
    user: CurrentUser = Depends(get_current_user),
) -> CurrentUser:
    return user


async def require_admin(
    user: CurrentUser = Depends(get_current_user),
) -> CurrentUser:
    if (user.role or "").lower() != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"error": "ADMIN_REQUIRED", "detail": "Admin access required."},
        )
    return user