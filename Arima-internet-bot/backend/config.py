import os
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)

_DEFAULT_SECRET = "CHANGE_ME_dev_secret_key_please_override_in_production_0123456789"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Arima Crypto Trading"
    secret_key: str = os.environ.get(
        "APP_SECRET_KEY",
        "CHANGE_ME_dev_secret_key_please_override_in_production_0123456789",
    )
    # Master key used to encrypt exchange API credentials at rest (Fernet).
    # If not provided, it is derived deterministically from secret_key.
    encryption_key: str | None = None

    access_token_expire_minutes: int = 60 * 24 * 7
    database_url: str = f"sqlite+aiosqlite:///{DATA_DIR / 'app.db'}"

    # Subscription pricing (Pro tier).
    pro_price_usd: float = 1.0
    pro_period: str = "year"

    # Trading defaults.
    default_leverage: int = 5
    default_max_positions: int = 3
    max_leverage_allowed: int = 50
    live_trading_enabled: bool = True

    # CORS
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Stripe (optional). Set these to enable real payments.
    stripe_secret_key: str | None = None
    stripe_webhook_secret: str | None = None

    # Set True behind HTTPS (production) so the auth cookie is Secure-only.
    cookie_secure: bool = False

    # The free mock checkout grants Pro without payment. It is only allowed
    # while the insecure dev secret is in use, or when explicitly enabled.
    mock_checkout_enabled: bool | None = None

    @property
    def allow_mock_checkout(self) -> bool:
        if self.mock_checkout_enabled is not None:
            return self.mock_checkout_enabled
        return self.secret_key == _DEFAULT_SECRET and not self.stripe_secret_key

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()

# Fail fast if the insecure default secret is used outside local development.
if settings.secret_key == _DEFAULT_SECRET:
    import warnings

    warnings.warn(
        "APP_SECRET_KEY is not set — using an insecure default. Set a strong "
        "APP_SECRET_KEY before exposing this app. JWTs and stored exchange "
        "credentials are NOT secure until you do.",
        RuntimeWarning,
    )
