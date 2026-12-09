"""Tiny in-memory sliding-window rate limiter (no external deps).

Intended for auth endpoints. Per-process only; put a real limiter (or the
proxy) in front for multi-worker production deployments.
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

_lock = threading.Lock()
_buckets: dict[str, deque] = defaultdict(deque)


def allow(key: str, limit: int, window_seconds: float) -> bool:
    """Record a hit for `key`; return True if under `limit` within the window."""
    now = time.monotonic()
    with _lock:
        q = _buckets[key]
        while q and now - q[0] > window_seconds:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
        return True


def client_key(request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        # the last entry is added by the nearest proxy; earlier ones are client-supplied
        return fwd.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"