import hashlib
import hmac
import json
import time

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import payments
import subscriptions
from config import settings
from database import PaymentOrder, User, get_session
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


# ---------- crypto payment rails ----------

class PayRequest(BaseModel):
    method: str  # manual | nowpayments | btcpay
    coin: str | None = None


class TxidRequest(BaseModel):
    txid: str


@router.get("/payments/methods")
async def payment_methods(user: User = Depends(get_current_user)):
    return payments.available_methods()


@router.post("/payments")
async def create_payment(
    body: PayRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
    _csrf=Depends(verify_csrf),
):
    try:
        order = await payments.create_order(session, user, body.method, body.coin)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception:
        raise HTTPException(status_code=502, detail="Payment provider error")
    await session.commit()
    await session.refresh(order)
    return payments.order_dict(order)


@router.get("/payments")
async def my_payments(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    await payments.expire_stale(session)
    await session.commit()
    res = await session.execute(
        select(PaymentOrder)
        .where(PaymentOrder.user_id == user.id)
        .order_by(PaymentOrder.id.desc())
        .limit(20)
    )
    return [payments.order_dict(o) for o in res.scalars()]


@router.post("/payments/{order_id}/submit")
async def submit_txid(
    order_id: int,
    body: TxidRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
    _csrf=Depends(verify_csrf),
):
    order = await payments.get_user_order(session, user, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.method != "manual":
        raise HTTPException(status_code=400, detail="Only manual orders accept a txid")
    if order.status not in ("pending", "submitted"):
        raise HTTPException(status_code=400, detail=f"Order is {order.status}")
    order.txid = body.txid.strip()
    order.status = "submitted"
    await session.commit()
    return payments.order_dict(order)


@router.post("/payments/{order_id}/confirm")
async def confirm_payment(
    order_id: int,
    session: AsyncSession = Depends(get_session),
    x_payment_token: str | None = Header(default=None),
):
    """Operator confirmation for manual crypto payments.

    Requires PAYMENT_ADMIN_TOKEN configured; send it as X-Payment-Token.
    """
    if not settings.payment_admin_token:
        raise HTTPException(status_code=501, detail="Admin confirmation not configured")
    if not x_payment_token or not hmac.compare_digest(
        x_payment_token, settings.payment_admin_token
    ):
        raise HTTPException(status_code=403, detail="Invalid admin token")
    res = await session.execute(select(PaymentOrder).where(PaymentOrder.id == order_id))
    order = res.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.status == "paid":
        return {"ok": True, "already": True}
    res_u = await session.execute(select(User).where(User.id == order.user_id))
    user = res_u.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    payments.mark_paid(order, user)
    await session.commit()
    return {"ok": True}


@router.post("/payments/webhook/nowpayments")
async def nowpayments_ipn(request: Request, session: AsyncSession = Depends(get_session)):
    body = await request.body()
    sig = request.headers.get("x-nowpayments-sig", "")
    if not payments.verify_nowpayments_signature(body, sig):
        raise HTTPException(status_code=400, detail="Invalid signature")
    return await payments.handle_nowpayments_ipn(session, body)


@router.post("/payments/webhook/btcpay")
async def btcpay_webhook(request: Request, session: AsyncSession = Depends(get_session)):
    try:
        data = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Bad payload")
    invoice_id = data.get("invoiceId")
    if not invoice_id:
        return {"ok": True, "ignored": True}
    return await payments.handle_btcpay_webhook(session, invoice_id)