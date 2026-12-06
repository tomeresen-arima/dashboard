"""Encryption helpers for storing exchange API credentials at rest.

Uses Fernet (AES-128-CBC + HMAC) from the `cryptography` package. The key is
either provided explicitly via settings.encryption_key or derived from the
application secret key so credentials are never stored in plaintext.
"""
import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from config import settings


def _derive_key() -> bytes:
    if settings.encryption_key:
        raw = settings.encryption_key.encode()
    else:
        raw = settings.secret_key.encode()
    digest = hashlib.sha256(raw).digest()
    return base64.urlsafe_b64encode(digest)


_FERNET = Fernet(_derive_key())


def encrypt(plaintext: str) -> str:
    if plaintext is None:
        return ""
    return _FERNET.encrypt(plaintext.encode()).decode()


def decrypt(token: str) -> str:
    if not token:
        return ""
    try:
        return _FERNET.decrypt(token.encode()).decode()
    except InvalidToken:
        # Do NOT treat the stored value as plaintext: if the key changed or the
        # data is corrupt, fail closed (empty) rather than using ciphertext as a
        # credential.
        return ""


def generate_key() -> str:
    """Convenience helper to produce a new Fernet key for settings.encryption_key."""
    return Fernet.generate_key().decode()