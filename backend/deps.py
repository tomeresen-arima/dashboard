from datetime import datetime, timezone
import secrets

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from auth import decode_token
from database import RevokedToken, User, UserSettings, get_session
from config import settings

COOKIE_NAME = "access_token"
CSRF_COOKIE_NAME = "csrf_token"


def set_auth_cookie(response, token: str) -> None:
    response.set_cookie(
        COOKIE_NAME,
        token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
        max_age=60 * 60 * 24 * 7,
    )


def set_csrf_cookie(response, token: str | None = None) -> str:
    if token is None:
        token = secrets.token_urlsafe(32)
    response.set_cookie(
        CSRF_COOKIE_NAME,
        token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
        max_age=60 * 60 * 24 * 7,
    )
    return token


def clear_auth_cookie(response) -> None:
    response.delete_cookie(COOKIE_NAME, path="/")
    response.delete_cookie(CSRF_COOKIE_NAME, path="/")


def _extract_token(request: Request, authorization: str | None) -> str | None:
    # Prefer the httpOnly cookie; fall back to the Authorization header for
    # non-browser clients / tests.
    token = request.cookies.get(COOKIE_NAME)
    if token:
        return token
    if authorization and authorization.lower().startswith("bearer "):
        return authorization.split(" ", 1)[1].strip()
    return None


async def get_current_user(
    request: Request,
    authorization: str | None = Header(default=None),
    session: AsyncSession = Depends(get_session),
) -> User:
    token = _extract_token(request, authorization)
    payload = decode_token(token) if token else None
    if not payload or "sub" not in payload or payload.get("typ") not in (None, "access"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )

    # Revocation: single-token (jti blocklist) and per-user (token_version).
    jti = payload.get("jti")
    if jti:
        rev = await session.execute(
            select(RevokedToken).where(RevokedToken.jti == jti)
        )
        if rev.scalar_one_or_none():
            raise HTTPException(status_code=401, detail="Token revoked")

    res = await session.execute(select(User).where(User.id == int(payload["sub"])))
    user = res.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    if payload.get("tv", 0) != user.token_version:
        raise HTTPException(status_code=401, detail="Token revoked")
    return user


async def verify_csrf(request: Request) -> None:
    """Double-submit CSRF check. Enforced only in production (cookie_secure)."""
    if not settings.cookie_secure:
        return  # localhost dev: requests are same-origin via proxy
    if COOKIE_NAME not in request.cookies:
        return  # bearer-token clients are not exposed to CSRF
    cookie_token = request.cookies.get(CSRF_COOKIE_NAME)
    header_token = request.headers.get("x-csrf-token")
    if not cookie_token or not header_token or cookie_token != header_token:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF token mismatch",
        )


async def get_or_create_settings(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> UserSettings:
    res = await session.execute(
        select(UserSettings).where(UserSettings.user_id == user.id)
    )
    st = res.scalar_one_or_none()
    if st is None:
        st = UserSettings(user_id=user.id)
        session.add(st)
        await session.commit()
        await session.refresh(st)
    return st


async def require_pro(user: User = Depends(get_current_user)) -> User:
    from subscriptions import is_pro_active

    if not is_pro_active(user):
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="Pro subscription required for this feature",
        )
    return user