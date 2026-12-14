from datetime import datetime
from typing import Optional

from pydantic import BaseModel, EmailStr, Field


# ---- Auth ----
class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    is_pro: bool
    email: str
    requires_2fa: bool = False
    challenge_token: Optional[str] = None


class TotpCodeRequest(BaseModel):
    code: str = Field(min_length=4, max_length=32)


class TotpVerifyRequest(BaseModel):
    challenge_token: str
    code: str = Field(min_length=4, max_length=32)


# ---- Settings ----
class SettingsUpdate(BaseModel):
    exchange_name: Optional[str] = None
    api_key: Optional[str] = None
    api_secret: Optional[str] = None
    # Step-up confirmation, required when changing exchange keys or enabling
    # live trading: a 2FA/backup code if 2FA is on, else the account password.
    confirm_code: Optional[str] = Field(default=None, max_length=32)
    confirm_password: Optional[str] = Field(default=None, max_length=256)
    testnet: Optional[bool] = None
    symbols: Optional[list[str]] = None
    risk_pct: Optional[float] = Field(default=None, ge=0.1, le=5)
    max_position_pct: Optional[float] = Field(default=None, ge=1, le=100)
    daily_loss_limit_pct: Optional[float] = Field(default=None, ge=0.5, le=50)
    paper_balance: Optional[float] = Field(default=None, ge=10, le=10_000_000)
    fee_pct: Optional[float] = Field(default=None, ge=0, le=2)
    telegram_token: Optional[str] = Field(default=None, max_length=100, pattern=r"^$|^\d+:[A-Za-z0-9_-]+$")
    telegram_chat_id: Optional[str] = Field(default=None, max_length=64, pattern=r"^$|^-?\d+$|^@\w+$")
    max_positions: Optional[int] = Field(default=None, ge=1, le=20)
    active_bot: Optional[str] = None
    live_trading: Optional[bool] = None
    auto_trade: Optional[bool] = None
    leverage: Optional[int] = Field(default=None, ge=1, le=125)
    preferred_asset: Optional[str] = Field(default=None, pattern="^(crypto|stocks|futures)$")
    default_amount_crypto: Optional[float] = Field(default=None, gt=0, le=1_000_000_000)
    default_amount_stocks: Optional[float] = Field(default=None, gt=0, le=1_000_000_000)
    default_amount_futures: Optional[float] = Field(default=None, gt=0, le=1_000_000_000)


class SettingsResponse(BaseModel):
    exchange_name: str
    has_api_key: bool
    api_key_fingerprint: str = ""
    api_validated_at: Optional[datetime] = None
    testnet: bool
    max_positions: int
    active_bot: str
    live_trading: bool
    auto_trade: bool
    symbols: list[str]
    risk_pct: float
    max_position_pct: float
    daily_loss_limit_pct: float
    paper_balance: float
    fee_pct: float
    has_telegram: bool
    telegram_chat_id: str
    live_allowed_by_server: bool
    leverage: int = 1
    preferred_asset: str = "crypto"
    default_amount_crypto: float = 0.01
    default_amount_stocks: float = 1.0
    default_amount_futures: float = 0.01


# ---- Bots / signals ----
class Signal(BaseModel):
    bot: str
    symbol: str
    side: str  # buy / sell
    strength: float  # 0..1
    price: float
    reason: str
    bar_ts: int = 0
    timestamp: datetime


class BotInfo(BaseModel):
    id: str
    name: str
    description: str
    symbols: list[str]
    preset: str
    timeframe: str
    params: dict


# ---- Trades ----
class TradeResponse(BaseModel):
    id: int
    bot: str
    symbol: str
    side: str
    amount: float
    price: float
    leverage: int
    asset_class: str = "crypto"
    mode: str
    status: str
    pnl: float
    created_at: datetime
    stop_price: Optional[float] = None
    take_price: Optional[float] = None
    exit_price: Optional[float] = None
    exit_reason: Optional[str] = None
    closed_at: Optional[datetime] = None


class PlaceOrderRequest(BaseModel):
    symbol: str = Field(pattern=r"^([A-Z0-9]{2,10}/[A-Z]{3,5}|[A-Z]{1,6})$")
    side: str = Field(pattern="^(buy|sell)$")
    amount: float = Field(gt=0, le=1_000_000_000)
    order_type: str = Field(default="market", pattern="^(market|limit)$")
    limit_price: Optional[float] = Field(default=None, gt=0)
    stop_pct: Optional[float] = Field(default=None, gt=0, le=90)
    take_pct: Optional[float] = Field(default=None, gt=0, le=90)
    asset_class: Optional[str] = Field(default=None, pattern="^(crypto|stocks|futures)$")
    leverage: int = Field(default=1, ge=1, le=125)


class TradeListResponse(BaseModel):
    trades: list[TradeResponse]
    total: int
    limit: int
    offset: int


# ---- Market ----
class PricePoint(BaseModel):
    symbol: str
    price: float
    change_24h: float
    ts: datetime


class SentimentPoint(BaseModel):
    symbol: str
    score: float  # -1..1
    label: str
    ts: datetime


class NewsItem(BaseModel):
    title: str
    url: str
    source: str
    ts: datetime


class OpenInterestPoint(BaseModel):
    symbol: str
    open_interest: float
    open_interest_value: float
    ts: datetime


# ---- Subscription ----
class SubscribeRequest(BaseModel):
    # Mock checkout: in production, integrate Stripe and verify webhook.
    token: Optional[str] = None


class SubscribeResponse(BaseModel):
    is_pro: bool
    pro_expires_at: Optional[datetime]
    message: str