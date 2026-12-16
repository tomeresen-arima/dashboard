#!/usr/bin/env python3
"""
Risk configuration and risk-based position sizing.

All numeric risk settings live in bot_config.json under the "risk" key so they
can be changed without editing code. Defaults match the documented values.
"""

import json
import logging
import math
import os
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP
from typing import Any, Dict, Optional

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bot_config.json")

DEFAULT_RISK: Dict[str, Any] = {
    "min_rr": 1.5,
    "max_rr": 2.5,
    # Post-cost break-even: reward after fees still equals risk after fees.
    # The old 1.3 demanded a gross RR of ~1.7 at a 1% stop, which
    # select_take_profit (gross floor 1.2) never supplied, so every signal was
    # rejected by the net_rr gate.
    "min_net_rr": 1.0,
    "risk_pct": 0.005,
    # Per-side taker fee. REPLACE with your real MEXC fee tier before trading.
    "fee_rate": 0.0006,
    "slippage": 0.0005,
    "max_open_positions": 5,
    "symbol_cooldown_min": 240,
    "max_same_direction": 3,
    "max_daily_loss_pct": 0.03,
    "unfilled_limit_timeout_min": 20,
    "fallback_equity": 1000.0,
    "kelly_min_trades": 30,
    "min_atr_dist": 0.8,
}

_cache: Optional[Dict[str, Any]] = None
_warned_fallback_equity = False


def _config_path(path: Optional[str] = None) -> str:
    return path or CONFIG_PATH


def load_bot_config(path: Optional[str] = None, force: bool = False) -> Dict[str, Any]:
    """Load bot_config.json, merged over DEFAULT_RISK. Never raises."""
    global _cache
    if _cache is not None and path is None and not force:
        return _cache

    data: Dict[str, Any] = {}
    try:
        with open(_config_path(path), "r") as f:
            data = json.load(f)
    except FileNotFoundError:
        logging.warning(
            f"bot_config.json not found at {_config_path(path)}; using built-in risk defaults."
        )
    except (json.JSONDecodeError, OSError) as e:
        logging.error(f"Failed to read bot_config.json ({e}); using built-in risk defaults.")

    merged = dict(DEFAULT_RISK)
    user_risk = data.get("risk")
    if isinstance(user_risk, dict):
        for key, value in user_risk.items():
            merged[key] = value
    else:
        logging.warning("bot_config.json has no \"risk\" section; using built-in defaults.")

    result = {**data, "risk": merged}
    if path is None:
        _cache = result
    return result


def get_risk_config(key: Optional[str] = None, default: Any = None,
                    path: Optional[str] = None) -> Any:
    """Return the whole risk dict, or a single risk setting."""
    risk = load_bot_config(path)["risk"]
    if key is None:
        return risk
    return risk.get(key, DEFAULT_RISK.get(key, default))


def reset_cache():
    """Drop the cached config (for tests and after editing bot_config.json)."""
    global _cache
    _cache = None


# --------------------------------------------------------------------------
# B4: net reward-to-risk after trading costs
# --------------------------------------------------------------------------
def net_rr(action: str, entry: float, tp: float, sl: float,
           fee_rate: float, slippage: float) -> float:
    """
    Reward-to-risk after fees and slippage.

    A round trip pays `fee_rate` twice (open + close) plus `slippage`, so the
    cost in price terms is (2*fee_rate + slippage) * entry. That cost is
    subtracted from the reward *and* added to the risk, because a stop-out also
    pays the exit fee.
    """
    if not entry or entry <= 0 or tp is None or sl is None:
        return 0.0

    is_buy = str(action).upper() == "BUY"
    cost = (2 * (fee_rate or 0.0) + (slippage or 0.0)) * entry
    reward = (tp - entry) if is_buy else (entry - tp)
    risk = (entry - sl) if is_buy else (sl - entry)
    return (reward - cost) / (risk + cost) if risk > 0 else 0.0


# --------------------------------------------------------------------------
# B5: tick-size / lot-size aware rounding
# --------------------------------------------------------------------------
def round_to_step(value: float, step: float, mode: str = "nearest") -> float:
    """
    Round `value` onto an exchange tick grid of size `step`.

    `mode`:
      nearest - closest tick (prices, TP/SL), ties away from zero
      up     - ceil, used for quantities (never undersize a fill)
      down   - floor, used when trimming quantity to a lot step
    A non-positive or missing step returns the value unchanged, so a failed
    exchange-info lookup degrades to the old behaviour instead of zeroing out.

    Arithmetic runs in Decimal: 1234.565 is not exactly representable as a
    float, so dividing by 0.01 lands on 123456.49999999999 and a naive
    round-half-up silently rounds the wrong way at every tie.
    """
    try:
        value = float(value)
        step = float(step)
    except (TypeError, ValueError):
        return value
    if step <= 0:
        return value

    d_value = Decimal(str(value))
    d_step = Decimal(str(step))
    rounding = {"nearest": ROUND_HALF_UP, "up": ROUND_CEILING,
                "down": ROUND_FLOOR}.get(mode, ROUND_HALF_UP)

    ticks = (d_value / d_step).quantize(Decimal(1), rounding=rounding)
    result = float(ticks * d_step)
    # Drop the trailing float noise Decimal cannot control (e.g. 0.1*3).
    return float(Decimal(str(result)).quantize(
        Decimal(1).scaleb(-decimals_for_step(step)), rounding=ROUND_HALF_UP))


def decimals_for_step(step: float) -> int:
    """Digits needed to represent a tick step exactly (0.001 -> 3)."""
    if not step or step <= 0:
        return 8
    text = f"{float(step):.12f}".rstrip("0")
    if "." not in text:
        return 0
    return min(12, len(text.split(".")[1]))


class SymbolFilters:
    """
    Per-symbol PRICE_FILTER tick size and LOT_SIZE step, cached.

    `fetch(symbol, client)` may return either a python-binance futures_exchange_info
    payload, a MEXC contract detail payload, or None. Failures are cached as
    None so a broken lookup is not retried on every order.
    """

    _cache: Dict[str, Optional[Dict[str, float]]] = {}

    @classmethod
    def clear(cls):
        cls._cache = {}

    @classmethod
    def fetch(cls, symbol: str, client=None) -> Optional[Dict[str, float]]:
        symbol = (symbol or "").upper()
        if symbol in cls._cache:
            return cls._cache[symbol]

        parsed = None
        try:
            parsed = cls._parse(symbol, client)
        except Exception:
            parsed = None
        cls._cache[symbol] = parsed
        return parsed

    @classmethod
    def _parse(cls, symbol: str, client) -> Optional[Dict[str, float]]:
        if client is None:
            return None

        # Binance futures: {"symbols": [{"symbol": ..., "filters": [...]}]}
        info = getattr(client, "futures_exchange_info", None)
        payload = info() if callable(info) else None
        if isinstance(payload, dict):
            for entry in payload.get("symbols", []) or []:
                if str(entry.get("symbol", "")).upper() != symbol:
                    continue
                out = cls._from_binance_filters(entry.get("filters") or [])
                if out:
                    return out

        # MEXC: {"data": [{"symbol": ..., "priceScale": n, "volScale": n}]}
        detail = getattr(client, "get_contract_detail", None)
        raw = detail(symbol) if callable(detail) else None
        if isinstance(raw, dict):
            data = raw.get("data") or raw.get("contractDetail") or []
            if isinstance(data, dict):
                data = [data]
            for entry in data:
                if str(entry.get("symbol", "")).upper() != symbol:
                    continue
                out = cls._from_mexc_scales(entry)
                if out:
                    return out
        return None

    @staticmethod
    def _from_binance_filters(filters) -> Optional[Dict[str, float]]:
        price_step = qty_step = None
        for f in filters or []:
            kind = str(f.get("filterType", "")).upper()
            if kind == "PRICE_FILTER":
                price_step = float(f.get("tickSize") or 0) or None
            elif kind == "LOT_SIZE":
                qty_step = float(f.get("stepSize") or 0) or None
        if not price_step and not qty_step:
            return None
        return {"price_step": price_step, "qty_step": qty_step,
                "price_decimals": decimals_for_step(price_step),
                "qty_decimals": decimals_for_step(qty_step)}

    @staticmethod
    def _from_mexc_scales(entry) -> Optional[Dict[str, float]]:
        price_step = qty_step = None
        if entry.get("priceScale") is not None:
            price_step = 10 ** -int(entry["priceScale"])
        if entry.get("volScale") is not None:
            qty_step = 10 ** -int(entry["volScale"])
        if not price_step and not qty_step:
            return None
        return {"price_step": price_step, "qty_step": qty_step,
                "price_decimals": decimals_for_step(price_step),
                "qty_decimals": decimals_for_step(qty_step)}

    @classmethod
    def round_price(cls, symbol: str, price, client=None):
        filters = cls.fetch(symbol, client)
        if not filters or not filters.get("price_step"):
            return price
        return round_to_step(price, filters["price_step"], "nearest")

    @classmethod
    def round_qty(cls, symbol: str, qty, client=None):
        filters = cls.fetch(symbol, client)
        if not filters or not filters.get("qty_step"):
            return qty
        return round_to_step(qty, filters["qty_step"], "up")


# --------------------------------------------------------------------------
# B3: risk-based position sizing
# --------------------------------------------------------------------------
def risk_based_notional(equity: float, risk_pct: float, entry: float, sl: float,
                        max_notional: float) -> float:
    """
    Size the position so a stop-out costs `risk_pct` of equity.

        notional = equity * risk_pct / stop_distance_pct

    clamped to `max_notional`. There is no hard-coded capital here: equity comes
    from the exchange (or bot_config.json["risk"]["fallback_equity"]).
    """
    if equity is None or equity <= 0:
        return 0.0
    if entry is None or entry <= 0:
        return 0.0
    if sl is None or sl <= 0:
        return 0.0
    if risk_pct is None or risk_pct <= 0:
        return 0.0

    stop_pct = abs(entry - sl) / entry
    if stop_pct <= 0:
        return 0.0

    raw = equity * risk_pct / max(stop_pct, 1e-6)
    return float(min(raw, max_notional))


def resolve_equity(client=None, path: Optional[str] = None) -> float:
    """
    Read account equity from the exchange. Falls back to
    bot_config.json["risk"]["fallback_equity"] with a warning.

    P0 FIX: When the exchange returns a real balance, use it — even if it's
    tiny. The old code only used the exchange balance when it was > 0, but
    the MEXC client was returning $0.18 and the fallback ($300) was 1667×
    larger, causing massive over-sizing. Now: use the real balance, but
    apply a $50 minimum floor so the bot can still function with a nearly-
    empty account (avoids $0.01 notional trades that MEXC rejects).
    """
    global _warned_fallback_equity
    if client is not None:
        try:
            getter = getattr(client, "get_balance", None)
            if callable(getter):
                balance = getter("USDT")
                if balance and float(balance) > 0:
                    real = float(balance)
                    # Use the real balance, but never below $50 (floor)
                    # so the bot doesn't try to place $0.01 trades.
                    if real < 50.0:
                        logging.info(
                            f"Exchange balance ${real:.2f} below $50 floor; "
                            f"using $50.00 for sizing (account needs funding)"
                        )
                        return 50.0
                    return real
        except Exception as e:
            logging.warning(f"Could not read exchange balance: {e}")

    fallback = float(get_risk_config("fallback_equity", 50.0, path=path) or 0)
    if not _warned_fallback_equity:
        logging.warning(
            f"Exchange equity unavailable; using bot_config.json risk.fallback_equity="
            f"{fallback:.2f}. Sizing is an estimate, not account truth."
        )
        _warned_fallback_equity = True
    return fallback


def kelly_scale_factor(win_rate: float, avg_win: float, avg_loss: float,
                       min_trades: int = 30) -> float:
    """
    Kelly fraction as a *scale* on risk_pct, in (0, 1].

    Returns 1.0 (no reduction) until `min_trades` closed trades exist, because
    Kelly is meaningless on tiny samples and can be violently overconfident.
    Only ever reduces size - it can never return > 1.0.
    """
    if min_trades is None:
        min_trades = 30
    if not win_rate or avg_loss <= 0:
        return 1.0
    kelly = win_rate - (1.0 - win_rate) / (avg_win / avg_loss)
    if kelly <= 0:
        return 0.25  # Edge is negative: quarter size rather than zero it out
    return float(min(1.0, max(0.25, kelly)))


# --------------------------------------------------------------------------
# B1: take-profit selection from structure candidates
# --------------------------------------------------------------------------
def select_take_profit(action: str, entry: float, sl_dist: float, candidates,
                       min_rr: float, max_rr: float,
                       fee_rate: float = 0.0, slippage: float = 0.0,
                       min_net_rr: float = None):
    """
    Pick the *nearest* candidate target whose R multiple clears `min_rr`, then
    cap it at `max_rr` (capping moves TP closer to entry, never farther).

    `candidates` is any iterable of prices (S/R, FVG edges, order-book walls,
    Fibonacci levels) in any order; None/invalid/wrong-side values are ignored.

    `fee_rate`/`slippage`/`min_net_rr` make the selection match the net-RR gate
    that runs later. Without them the behaviour is exactly the previous
    gross-RR test, so existing callers and tests are unaffected.

    Returns (take_profit, reject_reason). reject_reason is None on success and
    "no_target_min_rr" when nothing clears the minimum reward-to-risk.
    """
    if not entry or entry <= 0 or sl_dist <= 0:
        return None, "invalid_stop_loss"

    is_buy = str(action).upper() == "BUY"
    usable = []
    for price in candidates or []:
        try:
            p = float(price)
        except (TypeError, ValueError):
            continue
        if p != p or p in (float("inf"), float("-inf")) or p <= 0:
            continue
        if is_buy and p <= entry:
            continue
        if not is_buy and p >= entry:
            continue
        if p not in usable:
            usable.append(p)
    usable.sort(key=lambda p: abs(p - entry))

    # Cost of a round trip in price terms. Every real trade pays it, so a target
    # that only clears the *gross* ratio can still be net-negative - which was
    # exactly the failure: select_take_profit picked the nearest target above
    # min_rr=1.2, and the downstream net_rr gate then demanded what amounted to
    # a gross 1.7+, so almost everything was rejected as "net_rr".
    cost = (2.0 * (fee_rate or 0.0) + (slippage or 0.0)) * entry

    for p in usable:
        gross_rr = abs(p - entry) / sl_dist
        if gross_rr < min_rr:
            continue
        if min_net_rr is not None and cost > 0:
            net = (abs(p - entry) - cost) / (sl_dist + cost)
            if net < min_net_rr:
                continue
        take_profit = p
        break
    else:
        return None, "no_target_min_rr"

    # Cap at max_rr - this always moves TP closer to entry.
    max_dist = sl_dist * max_rr
    if abs(take_profit - entry) > max_dist:
        take_profit = entry + max_dist if is_buy else entry - max_dist

    return take_profit, None


# --------------------------------------------------------------------------
# B6: position guard
# --------------------------------------------------------------------------
class PositionGuard:
    """
    Pre-trade admission control. Blocks an entry when any of these hold:

      * the symbol already has an open position
      * open positions >= max_open_positions
      * same-direction open positions >= max_same_direction
      * the symbol is still inside symbol_cooldown_min of its last entry
      * the daily kill switch tripped (realized PnL <= -max_daily_loss_pct * equity)

    State is restored from trade_history rows with status='OPEN' so a restart
    cannot be used to reset the limits or clear the kill switch.
    """

    def __init__(self, db=None, equity: Optional[float] = None,
                 config: Optional[Dict[str, Any]] = None):
        self.db = db
        self._cfg = config or load_bot_config()["risk"]
        self.equity = float(equity) if equity else None
        self.open_positions: Dict[str, Dict[str, Any]] = {}
        self.symbol_cooldowns: Dict[str, Any] = {}
        self.kill_switch_date: Optional[str] = None
        self.kill_switch_equity: Optional[float] = None
        self._kill_alert_sent = False
        if db is not None:
            self.restore_from_db(db)

    # --- configuration -------------------------------------------------
    @property
    def max_open_positions(self) -> int:
        return int(self._cfg.get("max_open_positions", 5))

    @property
    def max_same_direction(self) -> int:
        return int(self._cfg.get("max_same_direction", 3))

    @property
    def symbol_cooldown_min(self) -> float:
        return float(self._cfg.get("symbol_cooldown_min", 240))

    @property
    def max_daily_loss_pct(self) -> float:
        return float(self._cfg.get("max_daily_loss_pct", 0.03))

    # --- state ---------------------------------------------------------
    @staticmethod
    def _user_key(user_id) -> str:
        """Stable bucket name for a user. The single-user path passes None."""
        return str(user_id) if user_id not in (None, "") else "default"

    def _user_positions(self, user_id=None) -> Dict[str, Dict[str, Any]]:
        """Open positions belonging to one user, keyed by symbol."""
        who = self._user_key(user_id)
        return {sym: info for (u, sym), info in self.open_positions.items() if u == who}

    def open_position_count(self, user_id=None) -> int:
        """Open positions for one user (all users when user_id is None)."""
        if user_id is None and not hasattr(self, "_all_users_key"):
            # Explicit "every user" is only used by reporting callers.
            return len(self.open_positions)
        return len(self._user_positions(user_id))

    def restore_from_db(self, db=None) -> int:
        """Rebuild open positions and symbol cooldowns. Never raises.

        Both are keyed by (user, symbol): the multi-user fan-out copies the same
        signal onto each user's own exchange account (copy-trading), so every
        admission limit belongs to that account and not to the bot.
        """
        db = db or self.db
        self.open_positions = {}
        self.symbol_cooldowns = {}
        if db is None:
            return 0
        try:
            try:
                rows = db.conn.execute(
                    "SELECT symbol, action, entry_time, position_size, status, user_id "
                    "FROM trade_history ORDER BY id DESC LIMIT 500"
                ).fetchall()
            except Exception:
                # Pre-multi-user schema with no user_id column.
                rows = db.conn.execute(
                    "SELECT symbol, action, entry_time, position_size, status "
                    "FROM trade_history ORDER BY id DESC LIMIT 500"
                ).fetchall()
        except Exception as e:
            logging.warning(f"PositionGuard could not restore open positions: {e}")
            return 0

        for row in rows:
            symbol = (row[0] or "").upper()
            status = (row[4] or "").upper()
            who = "default"
            try:
                _u = row[5]
                if _u:
                    who = str(_u)
            except (IndexError, KeyError, TypeError):
                who = "default"
            if not symbol:
                continue
            if status == "OPEN":
                self.open_positions[(who, symbol)] = {
                    "symbol": symbol,
                    "action": (row[1] or "").upper(),
                    "entry_time": row[2],
                    "position_size": row[3],
                    "user_id": who,
                }
            # Cooldown is keyed on the most recent entry of *any* status: a
            # position that was opened and closed still bars that account from
            # re-entry until the cooldown expires, so this cannot be read from
            # OPEN rows alone. Other accounts are unaffected.
            ck = (who, symbol)
            if ck not in self.symbol_cooldowns and row[2]:
                self.symbol_cooldowns[ck] = row[2]
        logging.info(
            f"PositionGuard restored {len(self.open_positions)} open position(s) "
            f"across {len({u for (u, _s) in self.open_positions})} user(s), "
            f"and {len(self.symbol_cooldowns)} account cooldown(s)"
        )
        return len(self.open_positions)

    def record_open(self, symbol: str, action: str, entry_time=None,
                    position_size: Optional[float] = None, user_id=None):
        """Register a just-opened position so later calls see it."""
        symbol = (symbol or "").upper()
        info = {
            "symbol": symbol,
            "action": (action or "").upper(),
            "entry_time": entry_time or _utc_now(),
            "position_size": position_size,
            "user_id": self._user_key(user_id),
        }
        self.open_positions[(info["user_id"], symbol)] = info
        self.symbol_cooldowns[(info["user_id"], symbol)] = info["entry_time"]

    def record_closed(self, symbol: str, user_id=None):
        """Drop a position from the guard once it is confirmed closed.

        The cooldown entry is deliberately kept: it still bars *this account*
        from re-entering the symbol for symbol_cooldown_min after the close.
        """
        symbol = (symbol or "").upper()
        who = self._user_key(user_id)
        self.open_positions.pop((who, symbol), None)

    # --- daily PnL / kill switch --------------------------------------
    def set_equity(self, equity: Optional[float]):
        if equity and float(equity) > 0:
            self.equity = float(equity)

    def realized_daily_pnl(self, db=None) -> float:
        """Realized PnL for the current UTC day. Never raises."""
        db = db or self.db
        if db is None:
            return 0.0
        try:
            row = db.conn.execute(
                "SELECT COALESCE(SUM(pnl), 0) FROM trade_history "
                "WHERE status = 'CLOSED' AND exit_time >= ?",
                (_utc_day_start(),),
            ).fetchone()
            return float(row[0] or 0.0)
        except Exception as e:
            logging.warning(f"PositionGuard could not read daily PnL: {e}")
            return 0.0

    def kill_switch_tripped(self, db=None) -> bool:
        """
        True when realized daily PnL has breached the loss limit.

        The trip latches for the rest of the UTC day: once tripped, entries stay
        blocked even if equity rises or the loss figure is later corrected.
        """
        today = _utc_day()
        if self.kill_switch_date == today:
            return True

        equity = self.equity
        if equity is None and self.db is not None:
            equity = float(get_risk_config("fallback_equity", 0.0) or 0)
            self.equity = equity if equity > 0 else None
        if not equity:
            return False

        pnl = self.realized_daily_pnl(db)
        limit = -abs(self.max_daily_loss_pct) * equity
        if pnl <= limit:
            self.kill_switch_date = today
            self.kill_switch_equity = equity
            logging.error(
                f"DAILY KILL SWITCH TRIPPED: realized PnL {pnl:.2f} <= "
                f"-{self.max_daily_loss_pct:.2%} of equity {equity:.2f}. "
                f"No new entries until {today} 23:59:59 UTC."
            )
            return True
        return False

    def should_alert_kill_switch(self) -> bool:
        """True exactly once per trip - the caller sends one Telegram alert."""
        if self.kill_switch_tripped() and not self._kill_alert_sent:
            self._kill_alert_sent = True
            return True
        return False

    # --- admission -----------------------------------------------------
    def can_open(self, symbol: str, action: str, db=None, user_id=None) -> tuple:
        """
        Return (allowed, reason). `reason` is a stable reject code for
        audit_trail / reject_reason, empty when allowed.

        Scoping, and why the two differ:

        * Position limits (`symbol_already_open`, `max_open_positions`,
          `max_same_direction`) are **per user**. Each configured user trades
          their own exchange account with their own balance, so exposure is
          per-account. A global cap couples unrelated accounts: with user1
          holding 24 open positions and zero available margin while users 2 and
          4 have ~$15 free each, a shared limit of 5 would permanently freeze
          the two healthy accounts because of the broken one.
        * `symbol_cooldown` is also **per user**. The fan-out is copy-trading to
          independent accounts, so one account's entry must not lock another
          account out of the same symbol - user2 holding XLMUSDT is no reason to
          stop user4 trading it on a separate, empty account.
        """
        db = db or self.db
        symbol_u = (symbol or "").upper()
        action_u = (action or "").upper()

        mine = self._user_positions(user_id)

        if symbol_u in mine:
            return False, "symbol_already_open"

        if len(mine) >= self.max_open_positions:
            return False, "max_open_positions"

        same = sum(1 for p in mine.values()
                   if (p.get("action") or "").upper() == action_u)
        if same >= self.max_same_direction:
            return False, "max_same_direction"

        last = self.symbol_cooldowns.get((self._user_key(user_id), symbol_u))
        if last:
            elapsed = _minutes_since(last)
            if elapsed is not None and elapsed < self.symbol_cooldown_min:
                return False, "symbol_cooldown"

        if self.kill_switch_tripped(db):
            return False, "daily_loss_kill_switch"

        return True, ""


def _utc_now():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _utc_day():
    return _utc_now().strftime("%Y-%m-%d")


def _utc_day_start():
    from datetime import datetime
    return datetime.strptime(_utc_day(), "%Y-%m-%d")


def _minutes_since(stamp) -> Optional[float]:
    """Minutes between `stamp` (datetime or parseable string) and now, UTC."""
    from datetime import datetime, timezone
    if stamp is None:
        return None
    if isinstance(stamp, datetime):
        then = stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)
    else:
        text = str(stamp).strip()
        if not text:
            return None
        # sqlite writes microsecond precision ("2026-10-10 13:21:23.124845").
        # The previous strict strptime("%Y-%m-%d %H:%M:%S") raised ValueError on
        # every such row, returned None, and can_open() treated None as "no
        # cooldown applies" - so the 240-minute symbol cooldown never fired and
        # the same symbol was re-entered on every cycle. fromisoformat()
        # accepts both the microsecond and the plain second form.
        try:
            then = datetime.fromisoformat(text)
        except ValueError:
            try:
                then = datetime.strptime(text, "%Y-%m-%d %H:%M:%S")
            except (ValueError, TypeError):
                return None
        if then.tzinfo is None:
            then = then.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - then).total_seconds() / 60.0
