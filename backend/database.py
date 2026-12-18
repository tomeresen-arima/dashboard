from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from config import settings


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255))
    is_pro: Mapped[bool] = mapped_column(Boolean, default=False)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    pro_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Incremented to revoke all outstanding JWTs for this user.
    token_version: Mapped[int] = mapped_column(Integer, default=0)
    # Two-factor auth: Fernet-encrypted TOTP secret (set at setup, only honored
    # once totp_enabled), JSON list of SHA-256 backup-code hashes, login audit.
    totp_secret_enc: Mapped[str] = mapped_column(Text, default="")
    totp_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    totp_backup_hashes: Mapped[str] = mapped_column(Text, default="")
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_login_ip: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )

    settings: Mapped["UserSettings"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    trades: Mapped[list["Trade"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class UserSettings(Base):
    __tablename__ = "user_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )

    # Encrypted exchange credentials (Fernet tokens, never plaintext).
    exchange_name: Mapped[str] = mapped_column(String(64), default="binance")
    api_key_enc: Mapped[str] = mapped_column(Text, default="")
    api_secret_enc: Mapped[str] = mapped_column(Text, default="")
    # Last successful live connection test with the stored credentials.
    api_validated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    testnet: Mapped[bool] = mapped_column(Boolean, default=True)

    leverage: Mapped[int] = mapped_column(Integer, default=settings.default_leverage)
    max_positions: Mapped[int] = mapped_column(
        Integer, default=settings.default_max_positions
    )
    active_bot: Mapped[str] = mapped_column(String(64), default="arimasna22")
    live_trading: Mapped[bool] = mapped_column(Boolean, default=False)
    auto_trade: Mapped[bool] = mapped_column(Boolean, default=False)

    bot_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    symbols: Mapped[str] = mapped_column(String(255), default="BTC/USDT,ETH/USDT,BNB/USDT")
    risk_pct: Mapped[float] = mapped_column(Float, default=1.0)
    max_position_pct: Mapped[float] = mapped_column(Float, default=15.0)
    daily_loss_limit_pct: Mapped[float] = mapped_column(Float, default=3.0)
    paper_balance: Mapped[float] = mapped_column(Float, default=1000.0)
    fee_pct: Mapped[float] = mapped_column(Float, default=0.25)  # round trip
    telegram_token_enc: Mapped[str] = mapped_column(Text, default="")
    telegram_chat_id: Mapped[str] = mapped_column(String(64), default="")

    # Trading preferences: preferred asset class + default order quantities.
    preferred_asset: Mapped[str] = mapped_column(String(16), default="crypto")  # crypto|stocks|futures
    default_amount_crypto: Mapped[float] = mapped_column(Float, default=0.01)
    default_amount_stocks: Mapped[float] = mapped_column(Float, default=1.0)
    default_amount_futures: Mapped[float] = mapped_column(Float, default=0.01)

    user: Mapped[User] = relationship(back_populates="settings")


class Trade(Base):
    __tablename__ = "trades"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    bot: Mapped[str] = mapped_column(String(64))
    symbol: Mapped[str] = mapped_column(String(32))
    side: Mapped[str] = mapped_column(String(8))  # buy / sell
    amount: Mapped[float] = mapped_column(Float)
    price: Mapped[float] = mapped_column(Float)
    leverage: Mapped[int] = mapped_column(Integer, default=1)
    asset_class: Mapped[str] = mapped_column(String(16), default="crypto")  # crypto|stocks|futures
    mode: Mapped[str] = mapped_column(String(16), default="paper")  # paper / live
    status: Mapped[str] = mapped_column(String(16), default="open")  # open/closed
    pnl: Mapped[float] = mapped_column(Float, default=0.0)
    exchange_order_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )

    stop_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    take_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    exit_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    exit_reason: Mapped[str | None] = mapped_column(String(16), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Set only for bot entries: preset name and the signal candle's open time.
    strategy: Mapped[str | None] = mapped_column(String(32), nullable=True)
    signal_ts: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Bot entries store their effective (possibly autolearn-adjusted) params as
    # JSON so exits use the same rules the entry was sized with, plus a JSON
    # take-profit ladder [{"price","qty","hit"}] for paper partial exits.
    params_json: Mapped[str] = mapped_column(Text, default="")
    tp_levels: Mapped[str] = mapped_column(Text, default="")

    user: Mapped[User] = relationship(back_populates="trades")


class PaymentOrder(Base):
    """A Pro subscription payment order (crypto rails)."""

    __tablename__ = "payment_orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    method: Mapped[str] = mapped_column(String(32))  # manual | nowpayments | btcpay
    coin: Mapped[str] = mapped_column(String(32), default="")
    amount_fiat: Mapped[float] = mapped_column(Float, default=1.0)  # EUR list price
    amount_crypto: Mapped[float | None] = mapped_column(Float, nullable=True)
    address: Mapped[str] = mapped_column(String(255), default="")
    memo: Mapped[str] = mapped_column(String(128), default="")
    txid: Mapped[str] = mapped_column(String(255), default="")
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending/submitted/paid/expired
    external_id: Mapped[str] = mapped_column(String(128), default="")
    pay_url: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
    paid_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class RevokedToken(Base):
    """JWT jti values revoked by logout, kept until their natural expiry."""

    __tablename__ = "revoked_tokens"

    jti: Mapped[str] = mapped_column(String(64), primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)


from sqlalchemy import event


def _normalize_db_url(url: str) -> tuple[str, dict]:
    """Accept Neon/libpq-style Postgres URLs (`postgres://...?sslmode=require`)
    and return an asyncpg URL + connect args. SQLite passes through unchanged.
    """
    connect_args: dict = {}
    if url.startswith(("postgres://", "postgresql://")):
        url = "postgresql+asyncpg://" + url.split("://", 1)[1]
    if url.startswith("postgresql+asyncpg://"):
        from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

        parts = urlparse(url)
        qs = [(k, v) for k, v in parse_qsl(parts.query) if k != "sslmode"]
        url = urlunparse(parts._replace(query=urlencode(qs)))
        connect_args["ssl"] = True  # Neon requires TLS; asyncpg rejects sslmode=
    return url, connect_args


_db_url, _db_connect_args = _normalize_db_url(settings.database_url)
engine = create_async_engine(_db_url, echo=False, future=True, connect_args=_db_connect_args)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


# SQLite: a busy timeout lets the background bot loop and request handlers
# writing concurrently wait instead of failing with "database is locked".
# NOTE: WAL is intentionally NOT enabled — it requires shared-memory mapping
# that fails on some filesystems (e.g. NTFS/exFAT mounts).
@event.listens_for(engine.sync_engine, "connect")
def _sqlite_pragmas(dbapi_conn, _record):
    try:
        cur = dbapi_conn.cursor()
        # Increase busy timeout to 30 seconds for external disks
        cur.execute("PRAGMA busy_timeout=30000")
        cur.execute("PRAGMA foreign_keys=ON")
        # Set journal mode to DELETE (more reliable on external disks)
        cur.execute("PRAGMA journal_mode=DELETE")
        # Set synchronous mode to NORMAL (better performance on external disks)
        cur.execute("PRAGMA synchronous=NORMAL")
        cur.close()
    except Exception:
        pass


async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(_add_missing_columns)


def _add_missing_columns(conn) -> None:
    """Lightweight migration so an existing app.db keeps working."""
    from sqlalchemy import inspect, text

    insp = inspect(conn)
    for table in Base.metadata.sorted_tables:
        have = {c["name"] for c in insp.get_columns(table.name)}
        for col in table.columns:
            if col.name in have:
                continue
            ddl = f"ALTER TABLE {table.name} ADD COLUMN {col.name} {col.type.compile(conn.dialect)}"
            default = col.default.arg if col.default is not None else None
            if isinstance(default, bool):
                ddl += f" DEFAULT {int(default)}"
            elif isinstance(default, (int, float)):
                ddl += f" DEFAULT {default}"
            elif isinstance(default, str):
                ddl += " DEFAULT '" + default.replace("'", "''") + "'"
            conn.execute(text(ddl))


async def get_session() -> AsyncSession:
    async with SessionLocal() as session:
        yield session