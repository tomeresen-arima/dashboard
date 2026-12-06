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
    pro_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Incremented to revoke all outstanding JWTs for this user.
    token_version: Mapped[int] = mapped_column(Integer, default=0)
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
    testnet: Mapped[bool] = mapped_column(Boolean, default=True)

    leverage: Mapped[int] = mapped_column(Integer, default=settings.default_leverage)
    max_positions: Mapped[int] = mapped_column(
        Integer, default=settings.default_max_positions
    )
    active_bot: Mapped[str] = mapped_column(String(64), default="arimasna22")
    live_trading: Mapped[bool] = mapped_column(Boolean, default=False)
    auto_trade: Mapped[bool] = mapped_column(Boolean, default=False)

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
    mode: Mapped[str] = mapped_column(String(16), default="paper")  # paper / live
    status: Mapped[str] = mapped_column(String(16), default="open")  # open/closed
    pnl: Mapped[float] = mapped_column(Float, default=0.0)
    exchange_order_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )

    user: Mapped[User] = relationship(back_populates="trades")


class RevokedToken(Base):
    """JWT jti values revoked by logout, kept until their natural expiry."""

    __tablename__ = "revoked_tokens"

    jti: Mapped[str] = mapped_column(String(64), primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)


from sqlalchemy import event

engine = create_async_engine(settings.database_url, echo=False, future=True)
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
        # Lightweight migration for older DBs missing the token_version column.
        from sqlalchemy import text

        cols = await conn.execute(text("PRAGMA table_info(users)"))
        names = {row[1] for row in cols}
        if "token_version" not in names:
            await conn.execute(
                text("ALTER TABLE users ADD COLUMN token_version INTEGER DEFAULT 0")
            )


async def get_session() -> AsyncSession:
    async with SessionLocal() as session:
        yield session