from datetime import datetime
from typing import Optional

from pydantic import BaseModel, EmailStr, Field


# ---- Auth ----
class RegisterRequest(BaseModel):
    email: EmailStr
    # bcrypt only uses the first 72 bytes and newer versions reject longer input.
    password: str = Field(min_length=8, max_length=72)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(max_length=72)


class BotToggleRequest(BaseModel):
    enabled: bool


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    is_pro: bool
    email: str


# ---- Settings ----
class SettingsUpdate(BaseModel):
    exchange_name: Optional[str] = None
    api_key: Optional[str] = None
    api_secret: Optional[str] = None
    testnet: Optional[bool] = None
    leverage: Optional[int] = Field(default=None, ge=1, le=50)
    max_positions: Optional[int] = Field(default=None, ge=1, le=20)
    active_bot: Optional[str] = None
    live_trading: Optional[bool] = None
    auto_trade: Optional[bool] = None


class SettingsResponse(BaseModel):
    exchange_name: str
    has_api_key: bool
    testnet: bool
    leverage: int
    max_positions: int
    active_bot: str
    live_trading: bool
    auto_trade: bool


# ---- Bots / signals ----
class Signal(BaseModel):
    bot: str
    symbol: str
    side: str  # buy / sell
    strength: float  # 0..1
    price: float
    reason: str
    timestamp: datetime


class BotInfo(BaseModel):
    id: str
    name: str
    description: str
    symbols: list[str]


# ---- Trades ----
class TradeResponse(BaseModel):
    id: int
    bot: str
    symbol: str
    side: str
    amount: float
    price: float
    leverage: int
    mode: str
    status: str
    pnl: float
    created_at: datetime


class PlaceOrderRequest(BaseModel):
    symbol: str = Field(min_length=3, max_length=32)
    side: str = Field(pattern="^(buy|sell)$")
    amount: float = Field(gt=0, le=1_000_000)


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
