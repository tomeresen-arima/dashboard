"""Read-only feed of signals produced by the standalone legacy bots.

Sources (files written by the bots running outside this app):
  - arimasna22.py  -> <dir>/trading_bot.db  table `signal_log`
  - cryptolive7ai.py -> <dir>/signal_trace.json

LEGACY_BOTS_DIR points at the folder containing those files. In Docker it is
bind-mounted read-only at the same host path, so the default works everywhere.
"""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone

import aiosqlite
from fastapi import APIRouter

from config import settings

log = logging.getLogger("legacy_signals")
router = APIRouter(prefix="/api/legacy", tags=["legacy"])

_trace_cache: tuple[float, list[dict]] | None = None


def _norm_symbol(sym: str) -> str:
    """'AVAXUSDT' -> 'AVAX/USDT'; 'XTZ/USDT' stays as-is."""
    s = (sym or "").strip().upper()
    if "/" in s:
        return s
    for quote in ("USDT", "USDC", "USD", "BTC", "ETH"):
        if s.endswith(quote) and len(s) > len(quote):
            return f"{s[:-len(quote)]}/{quote}"
    return s


def _side(action: str) -> str:
    a = (action or "").upper()
    if "BUY" in a or "LONG" in a:
        return "buy"
    if "SELL" in a or "SHORT" in a:
        return "sell"
    return a.lower() or "hold"


def _iso(ts: str | None) -> str | None:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.isoformat()
    except ValueError:
        return None


async def _arimasna22_signals(limit: int) -> list[dict]:
    db = os.path.join(settings.legacy_bots_dir, "trading_bot.db")
    if not os.path.exists(db):
        return []
    out = []
    try:
        async with aiosqlite.connect(f"file:{db}?mode=ro", uri=True) as con:
            con.row_factory = aiosqlite.Row
            cur = await con.execute(
                """SELECT ts, symbol, action, entry, tp, sl, confidence,
                          decision_score, regime, accepted, reject_reason,
                          outcome, r_multiple
                   FROM signal_log
                   WHERE accepted = 1
                   ORDER BY id DESC LIMIT ?""",
                (limit,),
            )
            for r in await cur.fetchall():
                out.append({
                    "source": "arimasna22",
                    "ts": _iso(r["ts"]),
                    "symbol": _norm_symbol(r["symbol"]),
                    "side": _side(r["action"]),
                    "action": r["action"],
                    "entry": r["entry"],
                    "tp": r["tp"],
                    "sl": r["sl"],
                    "confidence": r["confidence"],
                    "score": r["decision_score"],
                    "regime": r["regime"],
                    "accepted": bool(r["accepted"]),
                    "outcome": r["outcome"],
                    "r_multiple": r["r_multiple"],
                })
    except Exception:
        log.exception("failed to read legacy signal_log")
    return out


async def _cryptolive_signals(limit: int) -> list[dict]:
    path = os.path.join(settings.legacy_bots_dir, "signal_trace.json")
    if not os.path.exists(path):
        return []
    global _trace_cache
    try:
        mtime = os.path.getmtime(path)
        if _trace_cache and _trace_cache[0] == mtime:
            rows = _trace_cache[1]
        else:
            with open(path) as f:
                data = json.load(f)
            rows = list(data.values()) if isinstance(data, dict) else list(data)
            _trace_cache = (mtime, rows)
    except Exception:
        log.exception("failed to read signal_trace.json")
        return []

    def key(r: dict):
        return r.get("timestamp") or ""

    rows = sorted(rows, key=key, reverse=True)[:limit]
    out = []
    for r in rows:
        out.append({
            "source": "cryptolive7ai",
            "ts": _iso(r.get("timestamp")),
            "symbol": _norm_symbol(r.get("symbol", "")),
            "side": _side(r.get("action", "")),
            "action": r.get("action"),
            "entry": r.get("entry"),
            "tp": r.get("tp") or r.get("take_profit"),
            "sl": r.get("sl") or r.get("stop_loss"),
            "confidence": r.get("confidence"),
            "score": r.get("ai_score"),
            "regime": r.get("regime"),
            "accepted": True,
            "outcome": r.get("outcome"),
            "pnl": r.get("pnl"),
        })
    return out


@router.get("/signals")
async def legacy_signals(limit: int = 50):
    """Merged, newest-first feed of accepted signals from the standalone bots."""
    limit = max(1, min(limit, 200))
    rows = await _arimasna22_signals(limit) + await _cryptolive_signals(limit)
    rows = [r for r in rows if r.get("ts")]
    rows.sort(key=lambda r: r["ts"], reverse=True)
    return rows[:limit]


@router.get("/status")
async def legacy_status():
    """Which legacy bots are present and how fresh their signal files are."""
    d = settings.legacy_bots_dir
    db = os.path.join(d, "trading_bot.db")
    trace = os.path.join(d, "signal_trace.json")
    return {
        "dir": d,
        "available": os.path.isdir(d),
        "arimasna22": {
            "db": os.path.exists(db),
            "mtime": datetime.fromtimestamp(os.path.getmtime(db), tz=timezone.utc).isoformat()
            if os.path.exists(db) else None,
        },
        "cryptolive7ai": {
            "trace": os.path.exists(trace),
            "mtime": datetime.fromtimestamp(os.path.getmtime(trace), tz=timezone.utc).isoformat()
            if os.path.exists(trace) else None,
        },
    }
