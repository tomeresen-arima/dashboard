import asyncio
import time
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

import bot_manager, exchange, feeds, history, security, trader
from backtest import simulate, summarize
from bots import get_bot
from config import settings
from database import SessionLocal, Trade, User, UserSettings, init_db
from presets import PRESETS
from strategy import Prepared, StrategyParams, rsi

DAY = 86_400_000


def bars(closes, end_ts=None):
    end_ts = end_ts or (int(time.time() * 1000) // DAY - 1) * DAY
    n = len(closes)
    return [{"ts": end_ts - (n - 1 - i) * DAY, "open": c, "high": c * 1.01, "low": c * 0.99,
             "close": c, "volume": 1.0} for i, c in enumerate(closes)]


def dip_closes():
    up = [100 + i for i in range(80)]
    return up + [up[-1] - 4, up[-1] - 9]


def price(p):
    return {"BTC/USDT": {"price": p, "ts": datetime.now(timezone.utc).isoformat()}}


def settings_row(uid=1, **kw):
    base = dict(user_id=uid, max_positions=3, risk_pct=1.0, max_position_pct=15.0,
                daily_loss_limit_pct=3.0, paper_balance=1000.0, fee_pct=0.2,
                telegram_token_enc="", telegram_chat_id="", exchange_name="binance",
                api_key_enc=security.encrypt("k"), api_secret_enc=security.encrypt("s"), testnet=True)
    return UserSettings(**{**base, **kw})


def run(coro):
    return asyncio.run(coro)


async def fresh_session(uid):
    await init_db()
    s = SessionLocal()
    s.add(User(id=uid, email=f"{uid}@t.io", hashed_password="x"))
    await s.commit()
    return s


def test_rsi_and_entry_use_only_past_data():
    p = PRESETS["dip"]
    full = bars(dip_closes() + [200, 50, 300])
    i = len(dip_closes()) - 1
    assert Prepared(full, p).entry(i) == Prepared(full[: i + 1], p).entry(i) is True
    assert rsi([1, 2, 3, 4], 2)[-1] == 100


def test_backtest_costs_and_stop_first():
    p = StrategyParams(kind="momentum", timeframe="1d", trend_len=5, breakout_len=3,
                       stop_atr=1, take_atr=1, max_bars=10)
    c = bars([100 + i for i in range(40)])
    i = p.warmup  # first possible fill bar: make it hit stop AND target
    c[i]["low"], c[i]["high"] = 1, 1000
    first = simulate(c, p, cost=0.01)[0]
    assert first["reason"] == "stop" and first["ret"] < -0.01
    assert summarize([])["trades"] == 0


def test_position_size_limits_loss():
    usdt = trader.position_size(1000, 100, 80, 1.0, 50)
    assert usdt == pytest.approx(50)                       # 20% stop -> lose 10 = 1%
    assert trader.position_size(1000, 100, 99.9, 1.0, 15) == 150  # capped


def test_entry_once_then_exit_with_fees():
    async def go():
        async with await fresh_session(101) as s:
            st = settings_row(101)
            bot = get_bot("arimasna22")
            data = bars(dip_closes())
            now = data[-1]["ts"] + DAY + 60_000
            sigs = bot.signals({"BTC/USDT": data}, ["BTC/USDT"])
            assert len(sigs) == 1
            late = await trader.enter(s, st, bot, sigs, price(170), "paper", now_ms=now + 5 * 3_600_000)
            assert late == []
            first = await trader.enter(s, st, bot, sigs, price(170), "paper", now_ms=now)
            again = await trader.enter(s, st, bot, sigs, price(170), "paper", now_ms=now)
            assert len(first) == 1 and again == []
            t = first[0]
            assert t.stop_price < 170 and t.amount * t.price <= 150.01
            async def candles(sym, tf):
                return data
            assert await trader.manage_exits(s, st, price(169), candles) == []
            stale = {"BTC/USDT": {"price": 1, "ts": "2020-01-01T00:00:00+00:00"}}
            assert await trader.manage_exits(s, st, stale, candles) == []
            done = await trader.manage_exits(s, st, price(t.stop_price - 1), candles)
            assert done[0].exit_reason == "stop" and done[0].pnl < 0
            gross = (done[0].exit_price - done[0].price) * done[0].amount
            assert done[0].pnl < gross                      # fees charged
    run(go())


def test_time_and_signal_exits_match_backtest_rules():
    data = bars(dip_closes() + [300])
    t = Trade(side="buy", strategy="dip", stop_price=1, take_price=None,
              created_at=datetime.fromtimestamp(data[-1]["ts"] / 1000 + 10, tz=timezone.utc))
    assert trader.exit_reason(t, 300, data) == "signal"
    flat = bars([100] * 90)
    t.created_at = datetime.fromtimestamp(flat[-30]["ts"] / 1000, tz=timezone.utc)
    assert trader.exit_reason(t, 100, flat) == "time"
    t.created_at = datetime.now(timezone.utc)               # entry candle not closed yet
    assert trader.exit_reason(t, 100, flat) is None


def test_daily_loss_limit_blocks_entries():
    async def go():
        async with await fresh_session(102) as s:
            st = settings_row(102)
            s.add(Trade(user_id=102, bot="x", symbol="ETH/USDT", side="buy", amount=1, price=1,
                        mode="paper", status="closed", pnl=-50, closed_at=datetime.now(timezone.utc)))
            await s.commit()
            bot = get_bot("arimasna22")
            data = bars(dip_closes())
            sigs = bot.signals({"BTC/USDT": data}, ["BTC/USDT"])
            assert await trader.enter(s, st, bot, sigs, price(170), "paper",
                                      now_ms=data[-1]["ts"] + DAY + 1000) == []
    run(go())


class FakeExchange:
    orders: list = []
    sandbox_fails = False

    def __init__(self, cfg): pass
    def set_sandbox_mode(self, on):
        if self.sandbox_fails:
            raise RuntimeError("no sandbox")
    def load_markets(self): pass
    def market(self, s): return {"base": "BTC", "limits": {"amount": {"min": 0.0001}, "cost": {"min": 5}}}
    def amount_to_precision(self, s, a): return f"{a:.5f}"
    def create_order(self, s, kind, side, qty, price):
        FakeExchange.orders.append((side, qty))
        return {"id": str(len(self.orders)), "filled": qty, "average": price,
                "fees": [{"currency": "BTC", "cost": qty * 0.001}] if side == "buy" else []}
    def fetch_balance(self):
        bought = FakeExchange.orders[0][1]
        return {"BTC": {"free": bought * 0.999}, "USDT": {"total": 1000}}


def test_live_spot_safety(monkeypatch):
    monkeypatch.setattr(exchange.ccxt, "binance", FakeExchange)
    async def go():
        async with await fresh_session(103) as s:
            st = settings_row(103)
            args = dict(bot="manual", symbol="BTC/USDT", amount=0.01, price=1000.0, mode="live")
            monkeypatch.setattr(settings, "live_trading_enabled", False)
            with pytest.raises(ValueError, match="switched off"):
                await exchange.execute_trade(s, 103, st, side="buy", **args)
            monkeypatch.setattr(settings, "live_trading_enabled", True)
            with pytest.raises(ValueError, match="spot"):
                await exchange.execute_trade(s, 103, st, side="sell", **args)
            FakeExchange.sandbox_fails = True
            with pytest.raises(ValueError, match="NOT sent"):
                await exchange.execute_trade(s, 103, st, side="buy", **args)
            assert FakeExchange.orders == []
            FakeExchange.sandbox_fails = False
            t = await exchange.execute_trade(s, 103, st, side="buy", stop_price=900.0, **args)
            assert t.amount == pytest.approx(0.01 * 0.999)
            await asyncio.gather(exchange.close_trade(s, 103, st, t, 1100.0),
                                 exchange.close_trade(s, 103, st, t, 1100.0))
            assert [o[0] for o in FakeExchange.orders] == ["buy", "sell"]
    run(go())


def test_api_flow(monkeypatch):
    monkeypatch.setattr(bot_manager, "start", lambda: None)
    async def snap():
        return {"prices": price(100.0)}
    monkeypatch.setattr(feeds, "get_market_snapshot", snap)
    async def hist(sym, tf, n=400):
        return bars([100 + (i % 17) + i * 0.2 for i in range(n)])
    monkeypatch.setattr(history, "candles", hist)
    from main import app
    with TestClient(app) as c:
        r = c.post("/api/auth/register", json={"email": "u@example.com", "password": "abcd1234"})
        token = r.json()["access_token"]
        assert c.post("/api/bots/toggle", json={"enabled": False}).status_code == 200
        assert c.get("/api/bots/status").json()["enabled"] is False
        o = c.post("/api/trades", json={"symbol": "BTC/USDT", "side": "buy", "amount": 1, "stop_pct": 5})
        assert o.status_code == 201 and o.json()["stop_price"] == 95
        assert c.post("/api/trades/close-all").json() == {"closed": 1, "errors": []}
        perf = c.get("/api/bots/performance").json()
        assert perf["closed_trades"] == 1 and perf["realized"] < 0 and perf["win_rate"] == 0
        assert "BTC/USDT" in c.get("/api/trades/export").text
        assert c.put("/api/settings", json={"auto_trade": True}).status_code == 402
        assert c.put("/api/settings", json={"symbols": ["FOO/USDT"]}).status_code == 400
        bt = c.post("/api/bots/backtest", json={"bot": "arimasna22", "symbol": "BTC/USDT", "days": 365})
        assert bt.status_code == 200 and "win_rate" in bt.json()
        assert c.post("/api/subscription/subscribe", json={}).status_code == 200
        ok = c.put("/api/settings", json={"auto_trade": True, "risk_pct": 0.5,
                                          "telegram_token": "123:abc", "telegram_chat_id": "42"})
        assert ok.json()["risk_pct"] == 0.5 and ok.json()["has_telegram"] is True
        assert c.put("/api/settings", json={"live_trading": True}).status_code == 400
        monkeypatch.setattr(settings, "allow_mock_checkout", False)
        assert c.post("/api/subscription/subscribe", json={}).status_code == 403
        c.cookies.clear()
        assert c.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 200


def test_old_database_is_migrated(tmp_path):
    import sqlite3
    from sqlalchemy import create_engine
    from database import Base, _add_missing_columns
    db = tmp_path / "old.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE user_settings (id INTEGER PRIMARY KEY, user_id INTEGER)")
    con.execute("INSERT INTO user_settings VALUES (1, 1)")
    con.commit(); con.close()
    eng = create_engine(f"sqlite:///{db}")
    with eng.begin() as conn:
        Base.metadata.create_all(conn)
        _add_missing_columns(conn)
    row = sqlite3.connect(db).execute("SELECT risk_pct, bot_enabled, symbols FROM user_settings").fetchone()
    assert row == (1.0, 1, "BTC/USDT,ETH/USDT,BNB/USDT")


def test_full_tick(monkeypatch):
    data = bars(dip_closes())
    async def refresh():
        return {"prices": price(170.0)}
    async def hist(sym, tf, n=400):
        return data
    monkeypatch.setattr(feeds, "refresh_market", refresh)
    monkeypatch.setattr(history, "candles", hist)
    async def go():
        await init_db()
        await bot_manager._tick()
    run(go())


def test_ml_features_and_outcome_recording():
    import math as _math
    from ml_models import Ensemble, RiverModel

    data = bars([100 + (i % 13) + i * 0.3 for i in range(260)])
    feats = Prepared(data, PRESETS["dip"]).features_at(len(data) - 1)
    assert feats and all(_math.isfinite(v) for v in feats.values())
    assert {"ret_1", "rsi", "atr_pct", "bb_pos"} <= set(feats)

    ens = Ensemble(min_confidence=0.55)
    ens.add_model(RiverModel())
    sig = ens.predict(feats, barrier_pct=0.01)
    ens.record_outcome(sig, went_up=True)
    assert sig.resolved is True
    if sig.raw_p_up is not None:      # river installed and warmed up
        assert ens.n_outcomes == 1


def test_stock_paper_trade_via_api(monkeypatch):
    monkeypatch.setattr(bot_manager, "start", lambda: None)
    import stock_feed

    async def snap():
        return {"prices": {}}
    monkeypatch.setattr(feeds, "get_market_snapshot", snap)

    async def stock_snap():
        return {"AAPL": {"price": 200.0}}
    monkeypatch.setattr(stock_feed, "get_stock_snapshot", stock_snap)

    from main import app
    with TestClient(app) as c:
        r = c.post("/api/auth/register", json={"email": "stock@example.com", "password": "abcd1234"})
        assert r.status_code == 201
        o = c.post("/api/trades", json={"symbol": "AAPL", "side": "buy", "amount": 2})
        assert o.status_code == 201, o.text
        assert o.json()["mode"] == "paper" and o.json()["price"] == 200.0
        closed = c.post(f"/api/trades/{o.json()['id']}/close")
        assert closed.status_code == 200 and closed.json()["status"] == "closed"


def test_limit_order_helper():
    class FakeLimitExchange:
        def load_markets(self):
            return {"BTC/USDT": {"base": "BTC", "limits": {"amount": {"min": 0.0001}, "cost": {"min": 5}}}}
        def amount_to_precision(self, s, a):
            return f"{a:.5f}"
        def create_order(self, s, kind, side, qty, price):
            return {"id": "1", "filled": 0, "average": None, "price": price, "status": "open"}

    ex = FakeLimitExchange()
    market = ex.load_markets()["BTC/USDT"]
    assert exchange._order_qty(ex, market, "BTC/USDT", "buy", 0.01, 900.0) == pytest.approx(0.01)
    with pytest.raises(ValueError, match="too small"):
        exchange._order_qty(ex, market, "BTC/USDT", "buy", 0.00001, 900.0)
    fill = exchange._limit_order(ex, "BTC/USDT", "buy", 0.01, 900.0)
    assert fill["status"] == "open" and fill["filled"] == 0 and fill["average"] == 900.0
