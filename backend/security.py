"""Encryption helpers for storing exchange API credentials at rest.

Uses Fernet (AES-128-CBC + HMAC) from the `cryptography` package. The primary
key comes from settings.encryption_key (required in production, separate from
the JWT secret); a legacy key derived from secret_key remains accepted for
decryption via MultiFernet so credentials saved before a dedicated key was
configured are not orphaned — they are re-encrypted under the primary key the
next time they are saved.
"""
import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from config import settings


def _derive_key(raw: str) -> bytes:
    digest = hashlib.sha256(raw.encode()).digest()
    return base64.urlsafe_b64encode(digest)


def _build_fernet() -> MultiFernet:
    primary_raw = settings.encryption_key or settings.secret_key
    keys = [_derive_key(primary_raw)]
    legacy = _derive_key(settings.secret_key)
    if legacy not in keys:
        keys.append(legacy)
    return MultiFernet([Fernet(k) for k in keys])


_FERNET = _build_fernet()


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


def fingerprint(plaintext: str) -> str:
    """Masked identifier for display/logging, e.g. '…a3f9'. Never reveals the key."""
    if not plaintext:
        return ""
    return f"…{plaintext[-4:]}" if len(plaintext) >= 4 else "set"


def generate_key() -> str:
    """Convenience helper to produce a new Fernet key for settings.encryption_key."""
    return Fernet.generate_key().decode()
