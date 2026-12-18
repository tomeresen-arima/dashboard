import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import security
import totp
from auth import (
    create_2fa_challenge,
    create_access_token,
    decode_token,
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
from schemas import LoginRequest, RegisterRequest, TokenResponse, TotpCodeRequest, TotpVerifyRequest
from subscriptions import is_pro_active, subscription_summary

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _touch_login(user: User, request: Request) -> None:
    user.last_login_at = datetime.now(timezone.utc)
    user.last_login_ip = (request.client.host if request.client else "") or ""


def _backup_hashes(user: User) -> list[str]:
    try:
        return list(json.loads(user.totp_backup_hashes or "[]"))
    except Exception:
        return []


def _check_code(user: User, code: str) -> bool:
    """Verify a TOTP code or a one-time backup code. Consumes backup codes;
    the caller is responsible for committing."""
    secret = security.decrypt(user.totp_secret_enc)
    if secret and totp.verify_code(secret, code):
        return True
    matched, remaining = totp.consume_backup_code(code, _backup_hashes(user))
    if matched:
        user.totp_backup_hashes = json.dumps(remaining)
    return matched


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
    _touch_login(user, request)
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
    _touch_login(user, request)
    await session.commit()
    if user.totp_enabled:
        # Password step passed; require the second factor before any session.
        challenge = create_2fa_challenge(user.id, user.token_version)
        return TokenResponse(
            access_token="", is_pro=is_pro_active(user), email=user.email,
            requires_2fa=True, challenge_token=challenge,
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


@router.post("/2fa/setup")
async def totp_setup(
    _csrf: None = Depends(verify_csrf),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Start 2FA setup: store a pending secret, return it + otpauth URI once."""
    if user.totp_enabled:
        raise HTTPException(status_code=400, detail="2FA is already enabled; disable it first")
    secret = totp.generate_secret()
    user.totp_secret_enc = security.encrypt(secret)
    await session.commit()
    return {"secret": secret, "otpauth_uri": totp.provisioning_uri(secret, user.email)}


@router.post("/2fa/enable")
async def totp_enable(
    body: TotpCodeRequest,
    _csrf: None = Depends(verify_csrf),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Confirm setup with a live code; returns one-time backup codes (shown once)."""
    secret = security.decrypt(user.totp_secret_enc)
    if not secret:
        raise HTTPException(status_code=400, detail="Run 2FA setup first")
    if not totp.verify_code(secret, body.code):
        raise HTTPException(status_code=401, detail="Invalid code — check your authenticator app")
    codes = totp.generate_backup_codes(8)
    user.totp_enabled = True
    user.totp_backup_hashes = json.dumps([totp.hash_backup_code(c) for c in codes])
    await session.commit()
    return {"ok": True, "backup_codes": codes}


@router.post("/2fa/verify", response_model=TokenResponse)
async def totp_verify(
    body: TotpVerifyRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
):
    """Second login step: exchange a valid code + challenge for a session."""
    if not allow(f"2fa:{client_key(request)}", limit=10, window_seconds=60):
        raise HTTPException(status_code=429, detail="Too many attempts, slow down")
    payload = decode_token(body.challenge_token)
    if not payload or payload.get("typ") != "2fa" or "sub" not in payload:
        raise HTTPException(status_code=401, detail="Code session expired — log in again")
    res = await session.execute(select(User).where(User.id == int(payload["sub"])))
    user = res.scalar_one_or_none()
    if not user or payload.get("tv", 0) != user.token_version or not user.totp_enabled:
        raise HTTPException(status_code=401, detail="Code session expired — log in again")
    if not _check_code(user, body.code):
        raise HTTPException(status_code=401, detail="Invalid code")
    _touch_login(user, request)
    await session.commit()
    token, _ = create_access_token(user.id, user.token_version)
    set_auth_cookie(response, token)
    set_csrf_cookie(response)
    return TokenResponse(
        access_token=token, is_pro=is_pro_active(user), email=user.email
    )


@router.post("/2fa/disable")
async def totp_disable(
    body: TotpCodeRequest,
    _csrf: None = Depends(verify_csrf),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    if not user.totp_enabled:
        raise HTTPException(status_code=400, detail="2FA is not enabled")
    if not _check_code(user, body.code):
        raise HTTPException(status_code=401, detail="Invalid code")
    user.totp_enabled = False
    user.totp_secret_enc = ""
    user.totp_backup_hashes = ""
    await session.commit()
    return {"ok": True}


@router.get("/me")
async def me(user: User = Depends(get_current_user)):
    return {
        "id": user.id,
        "email": user.email,
        "is_pro": is_pro_active(user),
        "is_admin": bool(getattr(user, "is_admin", False)),
        "subscription": subscription_summary(user),
        "totp_enabled": user.totp_enabled,
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
        "last_login_ip": user.last_login_ip or "",
    }