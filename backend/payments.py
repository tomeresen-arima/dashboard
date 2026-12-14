"""Crypto payment rails for the Pro subscription (€1/year).

Supported methods:
  - "manual": direct transfer to operator-configured wallets
    (PAYMENT_WALLETS="BTC=addr,USDT_TRC20=addr,..."). The payer submits a txid;
    an operator confirms via the admin endpoint (PAYMENT_ADMIN_TOKEN).
  - "nowpayments": NOWPayments invoice API + signed IPN webhook.
  - "btcpay": self-hosted BTCPay Server (Greenfield API + server-verified webhook).

Amounts are quoted in USD (pro_price_usd) with a small unique "dust" amount per
order so transfers can be matched on-chain.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database import PaymentOrder, User

# Coin ticker -> CoinGecko id for USD pricing.
COIN_IDS = {
    "BTC": "bitcoin",
    "ETH": "ethereum",
    "LTC": "litecoin",
    "SOL": "solana",
    "DOGE": "dogecoin",
    "TRX": "tron",
    "XRP": "ripple",
    "USDT_TRC20": "tether",
    "USDT_ERC20": "tether",
    "USDC_TRC20": "usd-coin",
    "USDC_ERC20": "usd-coin",
}

STABLECOINS = {"USDT_TRC20", "USDT_ERC20", "USDC_TRC20", "USDC_ERC20"}

NOWPAYMENTS_API = "https://api.nowpayments.io/v1"
COINGECKO_API = "https://api.coingecko.com/api/v3/simple/price"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def configured_wallets() -> dict[str, str]:
    """Parse PAYMENT_WALLETS="BTC=addr,USDT_TRC20=addr,..."."""
    out: dict[str, str] = {}
    for part in (settings.payment_wallets or "").split(","):
        if "=" in part:
            coin, addr = part.split("=", 1)
            if coin.strip() and addr.strip():
                out[coin.strip().upper()] = addr.strip()
    return out


def available_methods() -> dict:
    """Which payment rails are configured, and which coins each supports."""
    return {
        "price_eur": settings.pro_price_eur,
        "price_usd": settings.pro_price_usd,
        "manual_coins": sorted(configured_wallets().keys()),
        "nowpayments": bool(settings.nowpayments_api_key),
        "btcpay": bool(settings.btcpay_host and settings.btcpay_api_key and settings.btcpay_store_id),
        "admin_confirm": bool(settings.payment_admin_token),
    }


async def _coin_usd_price(coin: str) -> float | None:
    cg_id = COIN_IDS.get(coin.upper())
    if not cg_id:
        return None
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.get(
                COINGECKO_API, params={"ids": cg_id, "vs_currencies": "usd"}
            )
            r.raise_for_status()
            return float(r.json()[cg_id]["usd"])
    except Exception:
        return None


def _order_amount_usd() -> float:
    """List price plus a unique 1-99 cent dust amount for on-chain matching."""
    dust = secrets.randbelow(99) / 100.0
    return round(settings.pro_price_usd + dust, 2)


async def create_order(
    session: AsyncSession, user: User, method: str, coin: str | None = None
) -> PaymentOrder:
    method = method.lower()
    methods = available_methods()
    order = PaymentOrder(
        user_id=user.id,
        method=method,
        coin=(coin or "").upper(),
        amount_fiat=settings.pro_price_eur,
        status="pending",
        expires_at=_now() + timedelta(hours=settings.payment_order_ttl_hours),
    )
    session.add(order)
    await session.flush()  # assign order.id
    order.memo = f"ARIMA-{order.id}"

    if method == "manual":
        wallets = configured_wallets()
        if order.coin not in wallets:
            raise ValueError(f"Unsupported coin '{order.coin}'. Supported: {', '.join(sorted(wallets))}")
        order.address = wallets[order.coin]
        usd = _order_amount_usd()
        if order.coin in STABLECOINS:
            order.amount_crypto = usd
        else:
            price = await _coin_usd_price(order.coin)
            if not price:
                raise ValueError(f"Cannot price {order.coin} right now; try another coin")
            order.amount_crypto = round(usd / price, 8)
    elif method == "nowpayments":
        if not settings.nowpayments_api_key:
            raise ValueError("NOWPayments is not configured")
        usd = _order_amount_usd()
        base = settings.public_base_url.rstrip("/")
        payload = {
            "price_amount": usd,
            "price_currency": "usd",
            "order_id": str(order.id),
            "order_description": f"Arima Pro subscription (1 year) — order {order.id}",
            "ipn_callback_url": f"{base}/api/subscription/payments/webhook/nowpayments",
            "success_url": f"{base}/subscription?paid=1",
            "cancel_url": f"{base}/subscription?cancelled=1",
        }
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.post(
                f"{NOWPAYMENTS_API}/invoice",
                json=payload,
                headers={"x-api-key": settings.nowpayments_api_key},
            )
            r.raise_for_status()
            data = r.json()
        order.external_id = str(data.get("id", ""))
        order.pay_url = data.get("invoice_url", "")
        order.amount_crypto = data.get("pay_amount")
    elif method == "btcpay":
        if not (settings.btcpay_host and settings.btcpay_api_key and settings.btcpay_store_id):
            raise ValueError("BTCPay is not configured")
        host = settings.btcpay_host.rstrip("/")
        payload = {
            "amount": f"{settings.pro_price_usd:.2f}",
            "currency": "USD",
            "metadata": {
                "orderId": str(order.id),
                "itemDesc": f"Arima Pro subscription (1 year) — order {order.id}",
                "userId": str(user.id),
            },
            "checkout": {"redirectURL": f"{settings.public_base_url.rstrip('/')}/subscription?paid=1",
                         "redirectAutomatically": True},
        }
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.post(
                f"{host}/api/v1/stores/{settings.btcpay_store_id}/invoices",
                json=payload,
                headers={"Authorization": f"token {settings.btcpay_api_key}"},
            )
            r.raise_for_status()
            data = r.json()
        order.external_id = data.get("id", "")
        order.pay_url = data.get("checkoutLink", "")
    else:
        raise ValueError(f"Unknown payment method '{method}'")

    await session.flush()
    return order


def order_dict(o: PaymentOrder) -> dict:
    return {
        "id": o.id,
        "method": o.method,
        "coin": o.coin,
        "amount_fiat": o.amount_fiat,
        "amount_crypto": o.amount_crypto,
        "address": o.address,
        "memo": o.memo,
        "txid": o.txid,
        "status": o.status,
        "pay_url": o.pay_url,
        "created_at": o.created_at.isoformat() if o.created_at else None,
        "expires_at": o.expires_at.isoformat() if o.expires_at else None,
    }


async def get_user_order(session: AsyncSession, user: User, order_id: int) -> PaymentOrder | None:
    res = await session.execute(
        select(PaymentOrder).where(PaymentOrder.id == order_id, PaymentOrder.user_id == user.id)
    )
    return res.scalar_one_or_none()


def mark_paid(order: PaymentOrder, user: User) -> None:
    order.status = "paid"
    order.paid_at = _now()
    from subscriptions import activate_pro

    activate_pro(user)


async def expire_stale(session: AsyncSession) -> None:
    res = await session.execute(
        select(PaymentOrder).where(
            PaymentOrder.status.in_(["pending", "submitted"]),
            PaymentOrder.expires_at.isnot(None),
            PaymentOrder.expires_at < _now(),
        )
    )
    for o in res.scalars():
        o.status = "expired"


# ---------- webhook verification ----------

def verify_nowpayments_signature(body: bytes, sig: str) -> bool:
    """NOWPayments IPN signature: HMAC-SHA512 of the body with alphabetically
    sorted keys, keyed by IPN secret (falls back to the API key)."""
    secret = settings.nowpayments_ipn_secret or settings.nowpayments_api_key
    if not secret or not sig:
        return False
    try:
        data = json.loads(body)
        canonical = json.dumps(data, sort_keys=True, separators=(",", ":"))
        expected = hmac.new(secret.encode(), canonical.encode(), hashlib.sha512).hexdigest()
        return hmac.compare_digest(expected, sig)
    except Exception:
        return False


async def handle_nowpayments_ipn(session: AsyncSession, body: bytes) -> dict:
    sig = ""
    # signature is passed via header; caller verifies before calling this,
    # but we re-check defensively is the router's job.
    try:
        data = json.loads(body)
    except Exception:
        return {"ok": False}
    if data.get("payment_status") != "finished":
        return {"ok": True, "ignored": True}
    order_id = data.get("order_id")
    if not order_id or not str(order_id).isdigit():
        return {"ok": False}
    res = await session.execute(select(PaymentOrder).where(PaymentOrder.id == int(order_id)))
    order = res.scalar_one_or_none()
    if not order or order.method != "nowpayments" or order.status == "paid":
        return {"ok": True, "ignored": True}
    res_u = await session.execute(select(User).where(User.id == order.user_id))
    user = res_u.scalar_one_or_none()
    if user:
        mark_paid(order, user)
        await session.commit()
    return {"ok": True}


async def handle_btcpay_webhook(session: AsyncSession, invoice_id: str) -> dict:
    """BTCPay webhooks are verified server-to-server: fetch the invoice from
    the Greenfield API and only honor status Settled."""
    if not (settings.btcpay_host and settings.btcpay_api_key and settings.btcpay_store_id):
        return {"ok": False}
    host = settings.btcpay_host.rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.get(
                f"{host}/api/v1/stores/{settings.btcpay_store_id}/invoices/{invoice_id}",
                headers={"Authorization": f"token {settings.btcpay_api_key}"},
            )
            r.raise_for_status()
            inv = r.json()
    except Exception:
        return {"ok": False}
    if inv.get("status") not in ("Settled", "Complete"):
        return {"ok": True, "ignored": True}
    meta = inv.get("metadata") or {}
    order_id = meta.get("orderId") or (inv.get("checkout") or {}).get("redirectURL", "")
    if not order_id or not str(order_id).isdigit():
        return {"ok": False}
    res = await session.execute(select(PaymentOrder).where(PaymentOrder.id == int(order_id)))
    order = res.scalar_one_or_none()
    if not order or order.method != "btcpay" or order.status == "paid":
        return {"ok": True, "ignored": True}
    res_u = await session.execute(select(User).where(User.id == order.user_id))
    user = res_u.scalar_one_or_none()
    if user:
        mark_paid(order, user)
        await session.commit()
    return {"ok": True}
