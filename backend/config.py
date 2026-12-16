from pathlib import Path
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Arima Crypto Trading"
    # Read from APP_SECRET_KEY in the environment OR in backend/.env.
    secret_key: str = Field(
        default="CHANGE_ME_dev_secret_key_please_override_in_production_0123456789",
        validation_alias=AliasChoices("APP_SECRET_KEY", "SECRET_KEY"),
    )
    # Master key used to encrypt exchange API credentials at rest (Fernet).
    # If not provided, it is derived deterministically from secret_key.
    encryption_key: str | None = None

    access_token_expire_minutes: int = 60 * 24 * 7
    database_url: str = f"sqlite+aiosqlite:///{DATA_DIR / 'app.db'}"

    # Subscription pricing (Pro tier): €1/year — "as cheap as a coffee".
    pro_price_eur: float = 1.0
    pro_period: str = "year"

    # Trading defaults.
    default_leverage: int = 5
    default_max_positions: int = 3
    max_leverage_allowed: int = 50
    live_trading_enabled: bool = False  # master switch for real orders
    # Free "upgrade" button. Unset = only when not in production.
    allow_mock_checkout: bool | None = None

    # CORS
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Stripe (optional). Set these to enable real payments.
    stripe_secret_key: str | None = None
    stripe_webhook_secret: str | None = None

    # Public base URL of this backend, used to build payment callback URLs
    # (NOWPayments IPN, BTCPay redirect). e.g. https://api.example.com
    public_base_url: str = "http://localhost:8000"

    # Crypto payments for Pro (€1/year). Three rails are supported:
    #  - manual: user sends crypto to configured wallets and submits the txid;
    #    you confirm via the admin endpoint (PAYMENT_ADMIN_TOKEN).
    #  - nowpayments: invoice API + IPN webhook (needs NOWPAYMENTS_API_KEY).
    #  - btcpay: self-hosted BTCPay Server Greenfield API + webhook.
    pro_price_usd: float = 1.10  # ~€1
    payment_admin_token: str | None = None
    # Comma-separated "COIN=address" pairs, e.g.
    # "BTC=bc1q...,USDT_TRC20=T...,ETH=0x...,LTC=...,SOL=...,DOGE=...,TRX=...,XRP=..."
    payment_wallets: str = ""
    nowpayments_api_key: str | None = None
    nowpayments_ipn_secret: str | None = None
    btcpay_host: str | None = None       # e.g. https://pay.example.com
    btcpay_api_key: str | None = None
    btcpay_store_id: str | None = None
    payment_order_ttl_hours: int = 72

    # Folder with the standalone legacy bots' output files (trading_bot.db,
    # signal_trace.json). Read-only feed for /api/legacy/signals.
    legacy_bots_dir: str = "/home/tome/Documents/NEW_TRADING-BOT_GPT/futures"
    order_flow_entries: bool = True   # gate entries through vendored order-flow checks
    live_min_win_rate_pct: float = 75.0  # WR a bot must hold before live orders
    live_min_trades: int = 30            # recent trades before the WR gate applies
    live_gate_window: int = 50           # WR is measured over the last N closed trades
    live_demote_buffer_pct: float = 3.0  # demote below promote-threshold minus this

    # Set True behind HTTPS (production) so the auth cookie is Secure-only.
    cookie_secure: bool = False

    @property
    def is_production(self) -> bool:
        """Production = served over HTTPS (Secure cookies). Stricter secret
        requirements apply there; see the fail-fast checks at import below."""
        return self.cookie_secure

    @property
    def mock_checkout_allowed(self) -> bool:
        if self.allow_mock_checkout is not None:
            return self.allow_mock_checkout
        return not (self.cookie_secure or self.stripe_secret_key or self.stripe_webhook_secret)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()

# Fail fast if the insecure default secret is used outside local development.
_DEFAULT_SECRET = "CHANGE_ME_dev_secret_key_please_override_in_production_0123456789"
if settings.secret_key == _DEFAULT_SECRET:
    if settings.is_production:
        raise RuntimeError(
            "APP_SECRET_KEY is not set — refusing to start in production "
            "(COOKIE_SECURE=true). Set a strong random APP_SECRET_KEY.")
    import warnings

    warnings.warn(
        "APP_SECRET_KEY is not set — using an insecure default. Set a strong "
        "APP_SECRET_KEY before exposing this app. JWTs and stored exchange "
        "credentials are NOT secure until you do.",
        RuntimeWarning,
    )

# Production must use a dedicated credential-encryption key, separate from the
# JWT signing secret. Existing keys encrypted under the legacy derived key
# still decrypt (MultiFernet fallback in security.py) and are re-encrypted
# under the new key on next save.
if settings.is_production and not settings.encryption_key:
    raise RuntimeError(
        "ENCRYPTION_KEY is not set — refusing to start in production "
        "(COOKIE_SECURE=true). Exchange credentials must be encrypted with a "
        "dedicated key, separate from APP_SECRET_KEY. Generate one with: "
        'python -c "from security import generate_key; print(generate_key())"')
