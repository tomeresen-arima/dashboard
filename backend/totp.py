"""TOTP two-factor codes (RFC 6238) using only the standard library."""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

STEP_SECONDS = 30
DIGITS = 6


def generate_secret() -> str:
    """Random base32 secret (20 bytes), the kind authenticator apps accept."""
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _decode(secret: str) -> bytes:
    s = secret.strip().upper().replace(" ", "")
    s += "=" * (-len(s) % 8)
    return base64.b32decode(s)


def code_at(secret: str, at: float | None = None) -> str:
    counter = int((time.time() if at is None else at) // STEP_SECONDS)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(_decode(secret), msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    binary = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(binary % (10 ** DIGITS)).zfill(DIGITS)


def verify_code(secret: str, code: str, window: int = 1, at: float | None = None) -> bool:
    code = (code or "").strip().replace(" ", "")
    if not code.isdigit() or len(code) != DIGITS:
        return False
    t = time.time() if at is None else at
    for delta in range(-window, window + 1):
        if hmac.compare_digest(code_at(secret, t + delta * STEP_SECONDS), code):
            return True
    return False


def provisioning_uri(secret: str, account: str, issuer: str = "Arima Trading") -> str:
    label = quote(f"{issuer}:{account}", safe="")
    return (f"otpauth://totp/{label}?secret={secret}&issuer={quote(issuer, safe='')}"
            f"&algorithm=SHA1&digits={DIGITS}&period={STEP_SECONDS}")


def generate_backup_codes(n: int = 8) -> list[str]:
    codes = []
    for _ in range(n):
        raw = secrets.token_hex(4).upper()
        codes.append(f"{raw[:4]}-{raw[4:]}")
    return codes


def _normalize_backup(code: str) -> str:
    return (code or "").strip().upper().replace("-", "").replace(" ", "")


def hash_backup_code(code: str) -> str:
    return hashlib.sha256(_normalize_backup(code).encode()).hexdigest()


def consume_backup_code(code: str, hashes: list[str]) -> tuple[bool, list[str]]:
    """Return (matched, remaining_hashes). A matched code is removed (one-time)."""
    h = hash_backup_code(code)
    if h in hashes:
        return True, [x for x in hashes if x != h]
    return False, hashes
