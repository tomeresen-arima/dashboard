import hashlib
import hmac
import time

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import subscriptions
from config import settings
from database import User, get_session
from deps import get_current_user, verify_csrf
from schemas import SubscribeRequest, SubscribeResponse

router = APIRouter(prefix="/api/subscription", tags=["subscription"])


def _verify_stripe_signature(payload: bytes, sig_header: str, secret: str) -> bool:
    """Verify a Stripe `Stripe-Signature` header (HMAC-SHA256, t=..,v1=..)."""
    try:
        parts = dict(p.split("=", 1) for p in sig_header.split(","))
        t = parts.get("t", "")
        v1 = parts.get("v1", "")
        if not t or not v1:
            return False
        # Reject replays older than 5 minutes.
        if abs(time.time() - int(t)) > 300:
            return False
        signed = f"{t}.".encode() + payload
        expected = hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, v1)
    except Exception:
        return False


@router.get("")
@router.get("/me")
async def status(user: User = Depends(get_current_user)):
    return subscriptions.subscription_summary(user)


@router.post("/subscribe", response_model=SubscribeResponse)
async def subscribe(
    body: SubscribeRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
    _csrf=Depends(verify_csrf),
):
    """Mock checkout for local/demo use.

    In production, call this only from a verified payment webhook (e.g. Stripe)
    after confirming the €1/yr payment. The `token` field is a placeholder for
    a real payment intent id.
    """
    if not settings.mock_checkout_allowed:
        raise HTTPException(status_code=403, detail="Demo checkout is disabled; use real payment")
    subscriptions.activate_pro(user)
    await session.commit()
    await session.refresh(user)
    summary = subscriptions.subscription_summary(user)
    return SubscribeResponse(
        is_pro=summary["is_pro"],
        pro_expires_at=user.pro_expires_at,
        message="Pro activated (€1/year — as cheap as a coffee). Mock checkout — integrate Stripe for production.",
    )


@router.post("/webhook")
async def stripe_webhook(
    request: Request, session: AsyncSession = Depends(get_session)
):
    """Stripe webhook: verifies the signature, then grants Pro on success.

    Configure STRIPE_WEBHOOK_SECRET. Point a Stripe `checkout.session.completed`
    event at this URL. The user is identified via `client_reference_id` (set to
    the user id when creating the Checkout Session) or metadata.user_id.
    """
    if not settings.stripe_webhook_secret:
        raise HTTPException(status_code=501, detail="Stripe webhook not configured")

    payload = await request.body()
    sig = request.headers.get("stripe-signature", "")
    if not _verify_stripe_signature(payload, sig, settings.stripe_webhook_secret):
        raise HTTPException(status_code=400, detail="Invalid signature")

    import json

    try:
        event = json.loads(payload)
    except Exception:
        raise HTTPException(status_code=400, detail="Bad payload")

    if event.get("type") == "checkout.session.completed":
        obj = event.get("data", {}).get("object", {})
        ref = obj.get("client_reference_id")
        user_id = None
        if ref and str(ref).isdigit():
            user_id = int(ref)
        else:
            user_id = (obj.get("metadata") or {}).get("user_id")
        if user_id:
            res = await session.execute(
                select(User).where(User.id == int(user_id))
            )
            user = res.scalar_one_or_none()
            if user:
                subscriptions.activate_pro(user)
                await session.commit()

    return {"received": True}