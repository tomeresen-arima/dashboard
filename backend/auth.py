import uuid
from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt
from passlib.context import CryptContext

from config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def password_problem(password: str) -> str | None:
    """Return a human message if the password is too weak, else None."""
    if len(password) < 8:
        return "Password must be at least 8 characters."
    if not any(c.isalpha() for c in password):
        return "Password must contain a letter."
    if not any(c.isdigit() for c in password):
        return "Password must contain a digit."
    return None


def create_access_token(
    subject: str | int, token_version: int = 0, expires_minutes: int | None = None
) -> tuple[str, str]:
    """Return (token, jti). `tv` pins the token to a user's token_version so it
    can be revoked by bumping that version; `jti` allows single-token revocation.
    """
    jti = uuid.uuid4().hex
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=expires_minutes or settings.access_token_expire_minutes
    )
    payload = {"sub": str(subject), "tv": token_version, "jti": jti, "exp": expire}
    token = jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)
    return token, jti


def decode_token(token: str) -> dict | None:
    """Return the full payload (sub, tv, jti, exp) or None if invalid/expired."""
    try:
        return jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])
    except JWTError:
        return None