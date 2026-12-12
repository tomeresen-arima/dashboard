from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from auth import (
    create_access_token,
    hash_password,
    password_problem,
    verify_password,
)
from database import RevokedToken, User, UserSettings, get_session
from deps import (
    clear_auth_cookie,
    get_current_user,
    set_auth_cookie,
    verify_csrf,
    set_csrf_cookie,
)
from ratelimit import allow, client_key
from schemas import LoginRequest, RegisterRequest, TokenResponse
from subscriptions import is_pro_active, subscription_summary

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=TokenResponse, status_code=201)
async def register(
    body: RegisterRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
):
    if not allow(f"register:{client_key(request)}", limit=5, window_seconds=60):
        raise HTTPException(status_code=429, detail="Too many attempts, slow down")
    problem = password_problem(body.password)
    if problem:
        raise HTTPException(status_code=400, detail=problem)

    res = await session.execute(select(User).where(User.email == body.email))
    if res.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Email already registered")
    user = User(email=body.email, hashed_password=hash_password(body.password))
    session.add(user)
    await session.commit()
    await session.refresh(user)
    session.add(UserSettings(user_id=user.id))
    await session.commit()

    token, _ = create_access_token(user.id, user.token_version)
    set_auth_cookie(response, token)
    set_csrf_cookie(response)
    return TokenResponse(
        access_token=token, is_pro=is_pro_active(user), email=user.email
    )


@router.post("/login", response_model=TokenResponse)
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
):
    if not allow(f"login:{client_key(request)}", limit=10, window_seconds=60):
        raise HTTPException(status_code=429, detail="Too many attempts, slow down")
    res = await session.execute(select(User).where(User.email == body.email))
    user = res.scalar_one_or_none()
    if not user or not verify_password(body.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
        )
    token, _ = create_access_token(user.id, user.token_version)
    set_auth_cookie(response, token)
    set_csrf_cookie(response)
    return TokenResponse(
        access_token=token, is_pro=is_pro_active(user), email=user.email
    )


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
    _csrf=Depends(verify_csrf),
):
    """Revoke the current token (jti blocklist) and clear the cookie."""
    from auth import decode_token
    from deps import _extract_token

    token = _extract_token(request, None)
    payload = decode_token(token) if token else None
    if payload and payload.get("jti"):
        exp = payload.get("exp")
        if exp:
            from datetime import datetime, timezone

            session.add(
                RevokedToken(
                    jti=payload["jti"],
                    expires_at=datetime.fromtimestamp(exp, tz=timezone.utc),
                )
            )
            await session.commit()
    clear_auth_cookie(response)
    return {"ok": True}


@router.post("/revoke-all")
async def revoke_all(
    _csrf: None = Depends(verify_csrf),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Invalidate every outstanding token for the user (bumps token_version)."""
    user.token_version += 1
    await session.commit()
    return {"ok": True, "token_version": user.token_version}


@router.get("/me")
async def me(user: User = Depends(get_current_user)):
    return {
        "id": user.id,
        "email": user.email,
        "is_pro": is_pro_active(user),
        "subscription": subscription_summary(user),
    }