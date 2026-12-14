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


def test_totp_roundtrip():
    import totp as totp_mod

    secret = totp_mod.generate_secret()
    code = totp_mod.code_at(secret)
    assert totp_mod.verify_code(secret, code)
    assert not totp_mod.verify_code(secret, "xxxxxx")
    assert totp_mod.provisioning_uri(secret, "a@b.c").startswith("otpauth://totp/")
    codes = totp_mod.generate_backup_codes(2)
    hashes = [totp_mod.hash_backup_code(c) for c in codes]
    ok, rest = totp_mod.consume_backup_code(codes[0], hashes)
    assert ok and len(rest) == 1
    ok2, _ = totp_mod.consume_backup_code(codes[0], rest)
    assert not ok2


def test_2fa_full_flow(monkeypatch):
    import totp as totp_mod

    monkeypatch.setattr(bot_manager, "start", lambda: None)
    from main import app
    with TestClient(app) as c:
        r = c.post("/api/auth/register", json={"email": "twofa@example.com", "password": "abcd1234"})
        assert r.status_code == 201, r.text
        r = c.post("/api/auth/2fa/setup")
        assert r.status_code == 200, r.text
        secret = r.json()["secret"]
        assert r.json()["otpauth_uri"].startswith("otpauth://totp/")

        r = c.post("/api/auth/2fa/enable", json={"code": "xxxxxx"})
        assert r.status_code == 401
        r = c.post("/api/auth/2fa/enable", json={"code": totp_mod.code_at(secret)})
        assert r.status_code == 200, r.text
        backup = r.json()["backup_codes"]
        assert len(backup) == 8
        assert c.get("/api/auth/me").json()["totp_enabled"] is True

        assert c.post("/api/auth/logout").status_code == 200
        r = c.post("/api/auth/login", json={"email": "twofa@example.com", "password": "abcd1234"})
        assert r.status_code == 200 and r.json()["requires_2fa"] is True
        assert r.json()["access_token"] == ""
        challenge = r.json()["challenge_token"]
        assert c.get("/api/auth/me").status_code == 401
        # The challenge token itself must not authenticate anything.
        r = c.get("/api/auth/me", headers={"Authorization": f"Bearer {challenge}"})
        assert r.status_code == 401

        r = c.post("/api/auth/2fa/verify", json={"challenge_token": challenge, "code": "xxxxxx"})
        assert r.status_code == 401
        r = c.post("/api/auth/2fa/verify", json={"challenge_token": challenge, "code": backup[0]})
        assert r.status_code == 200 and r.json()["access_token"], r.text
        assert c.get("/api/auth/me").status_code == 200

        assert c.post("/api/auth/logout").status_code == 200
        r = c.post("/api/auth/login", json={"email": "twofa@example.com", "password": "abcd1234"})
        assert r.json()["requires_2fa"] is True
        r = c.post("/api/auth/2fa/verify",
                   json={"challenge_token": r.json()["challenge_token"], "code": totp_mod.code_at(secret)})
        assert r.status_code == 200, r.text

        r = c.post("/api/auth/2fa/disable", json={"code": totp_mod.code_at(secret)})
        assert r.status_code == 200, r.text
        assert c.post("/api/auth/logout").status_code == 200
        r = c.post("/api/auth/login", json={"email": "twofa@example.com", "password": "abcd1234"})
        assert r.json()["requires_2fa"] is False and r.json()["access_token"]


def test_settings_trading_preferences():
    from main import app
    with TestClient(app) as c:
        r = c.post("/api/auth/register", json={"email": "prefs@example.com", "password": "abcd1234"})
        assert r.status_code == 201, r.text
        r = c.put("/api/settings", json={
            "preferred_asset": "futures", "default_amount_crypto": 0.05,
            "default_amount_stocks": 3, "default_amount_futures": 0.02, "leverage": 10,
        })
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["preferred_asset"] == "futures" and body["leverage"] == 10
        assert body["default_amount_crypto"] == 0.05 and body["default_amount_stocks"] == 3
        assert body["default_amount_futures"] == 0.02
        assert c.put("/api/settings", json={"preferred_asset": "bonds"}).status_code == 422


def test_futures_paper_pnl(monkeypatch):
    monkeypatch.setattr(bot_manager, "start", lambda: None)
    state = {"price": 100.0}

    async def snap():
        return {"prices": {"BTC/USDT": {
            "symbol": "BTC/USDT", "price": state["price"], "change_24h": 0.0,
            "ts": datetime.now(timezone.utc).isoformat()}}}

    monkeypatch.setattr(feeds, "get_market_snapshot", snap)
    from main import app
    with TestClient(app) as c:
        r = c.post("/api/auth/register", json={"email": "futures@example.com", "password": "abcd1234"})
        assert r.status_code == 201, r.text
        o = c.post("/api/trades", json={"symbol": "BTC/USDT", "side": "buy", "amount": 1,
                                        "asset_class": "futures", "leverage": 5})
        assert o.status_code == 201, o.text
        assert o.json()["leverage"] == 5 and o.json()["asset_class"] == "futures"
        state["price"] = 110.0
        closed = c.post(f"/api/trades/{o.json()['id']}/close")
        assert closed.status_code == 200, closed.text
        # (110-100)*1*5 - fees((100+110)*1*0.0025/2) = 50 - 0.2625
        assert closed.json()["pnl"] == pytest.approx(49.7375, abs=0.01)


def test_db_url_normalization():
    from database import _normalize_db_url

    url, args = _normalize_db_url("postgres://u:p@ep-host.aws.neon.tech/db?sslmode=require")
    assert url == "postgresql+asyncpg://u:p@ep-host.aws.neon.tech/db"
    assert args == {"ssl": True}
    url2, args2 = _normalize_db_url("sqlite+aiosqlite:///./app.db")
    assert url2.startswith("sqlite") and args2 == {}


def test_risk_status_with_closed_trades(monkeypatch):
    """Regression: naive SQLite closed_at vs aware today_start raised TypeError
    (500) whenever the user had any closed trade."""
    monkeypatch.setattr(bot_manager, "start", lambda: None)

    async def snap():
        return {"prices": {"BTC/USDT": {
            "symbol": "BTC/USDT", "price": 100.0, "change_24h": 0.0,
            "ts": datetime.now(timezone.utc).isoformat()}}}

    monkeypatch.setattr(feeds, "get_market_snapshot", snap)
    from main import app
    with TestClient(app) as c:
        r = c.post("/api/auth/register", json={"email": "risky@example.com", "password": "abcd1234"})
        assert r.status_code == 201, r.text
        o = c.post("/api/trades", json={"symbol": "BTC/USDT", "side": "buy", "amount": 0.1})
        assert o.status_code == 201, o.text
        assert c.post(f"/api/trades/{o.json()['id']}/close").status_code == 200
        r = c.get("/api/bots/risk-status")
        assert r.status_code == 200, r.text
        assert r.json()["trading_allowed"] is True


def test_parse_rss_news():
    """RSS parser: valid items kept, items without link dropped, RFC822 dates
    converted to UTC ISO. (Live sources replaced CryptoCompare, which now
    returns 401 API-key-required.)"""
    xml = b"""<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel>
      <item><title>Bitcoin rallies</title><link>https://example.com/a</link>
        <pubDate>Sun, 13 Dec 2026 10:00:00 GMT</pubDate></item>
      <item><title>No link item</title>
        <pubDate>Sun, 13 Dec 2026 11:00:00 GMT</pubDate></item>
      <item><title>Bad date</title><link>https://example.com/b</link>
        <pubDate>not-a-date</pubDate><source>Wire</source></item>
    </channel></rss>"""
    items = feeds._parse_rss(xml, "Cointelegraph")
    assert [i["title"] for i in items] == ["Bitcoin rallies", "Bad date"]
    assert items[0]["ts"] == "2026-12-13T10:00:00+00:00"
    assert items[0]["source"] == "Cointelegraph"
    assert items[1]["source"] == "Wire"


def test_stock_screener_buy_hold_sell_signal():
    import stock_screener

    assert stock_screener.signal_for_score(90) == ("BUY", "Strong Buy")
    assert stock_screener.signal_for_score(65) == ("BUY", "Buy")
    assert stock_screener.signal_for_score(50) == ("HOLD", "Hold")
    assert stock_screener.signal_for_score(30) == ("SELL", "Reduce")
    assert stock_screener.signal_for_score(10) == ("SELL", "Sell")
    # Band boundaries.
    assert stock_screener.signal_for_score(60)[0] == "BUY"
    assert stock_screener.signal_for_score(40)[0] == "HOLD"
    assert stock_screener.signal_for_score(39.9)[0] == "SELL"


def test_stock_screener_technical_analysis():
    import stock_screener

    closes = [100.0 + i * 0.5 for i in range(300)]
    # Last bar is today's partial session: tiny volume. The surge is on the
    # last *completed* session (-2), which is what volume_ratio must use.
    volumes = [1000.0] * 298 + [3000.0, 400.0]
    t = stock_screener._technical_analysis(closes, volumes)
    assert t["technical_score"] > 60
    assert "ABOVE_SMA200" in t["signals"] and "UP_TREND" in t["signals"]
    assert "VOLUME_SURGE" in t["signals"]
    assert t["return_1m"] is not None and t["return_1m"] > 0
    assert t["dist_to_52w_high_pct"] == pytest.approx(0.0, abs=0.01)

    falling = [300.0 - i * 0.5 for i in range(300)]
    t2 = stock_screener._technical_analysis(falling, volumes)
    assert t2["technical_score"] < t["technical_score"]
    assert "BELOW_SMA200" in t2["signals"]


def test_stock_screener_fundamental_score():
    import stock_screener

    assert stock_screener._fundamental_score({}) is None
    # 1-2 fields rescaled to 0-100 is noise, not a score.
    assert stock_screener._fundamental_score({"analyst_upside_pct": 20}) is None
    assert stock_screener._fundamental_score({"trailing_pe": 10, "peg": 0.5}) is None
    strong = stock_screener._fundamental_score({
        "trailing_pe": 12, "peg": 0.8, "profit_margins": 0.3,
        "revenue_growth": 0.2, "earnings_growth": 0.2,
        "debt_to_equity": 20, "analyst_upside_pct": 15,
    })
    weak = stock_screener._fundamental_score({
        "trailing_pe": 60, "peg": 4, "profit_margins": 0.01,
        "revenue_growth": -0.1, "earnings_growth": -0.1,
        "debt_to_equity": 400, "analyst_upside_pct": -5,
    })
    assert strong is not None and strong > 80
    assert weak is not None and weak < strong


def test_exchange_key_stepup_and_test_connection(monkeypatch):
    """Changing exchange keys requires step-up confirmation (password, or a
    2FA code when 2FA is on); the saved key gets a fingerprint and can be
    validated via the read-only test-connection endpoint."""
    import totp as totp_mod

    monkeypatch.setattr(bot_manager, "start", lambda: None)
    monkeypatch.setattr(exchange.ccxt, "binance", FakeExchange)
    monkeypatch.setattr(FakeExchange, "fetch_balance", lambda self: {"USDT": {"total": 42}})
    from main import app
    with TestClient(app) as c:
        r = c.post("/api/auth/register", json={"email": "keys@example.com", "password": "abcd1234"})
        assert r.status_code == 201, r.text

        # No confirmation -> 403; wrong password -> 403; correct -> 200.
        assert c.put("/api/settings", json={"api_key": "testkey1234", "api_secret": "s3cr3t"}).status_code == 403
        assert c.put("/api/settings", json={"api_key": "testkey1234", "api_secret": "s3cr3t",
                                            "confirm_password": "wrongpass1"}).status_code == 403
        r = c.put("/api/settings", json={"api_key": "testkey1234", "api_secret": "s3cr3t",
                                         "confirm_password": "abcd1234"})
        assert r.status_code == 200, r.text
        assert r.json()["has_api_key"] is True
        assert r.json()["api_key_fingerprint"] == "…1234"
        assert r.json()["api_validated_at"] is None

        # Non-sensitive updates need no confirmation.
        assert c.put("/api/settings", json={"risk_pct": 2.0}).status_code == 200

        # Test connection validates the saved credentials and stamps the time.
        r = c.post("/api/settings/test-connection")
        assert r.status_code == 200, r.text
        assert r.json()["ok"] is True and r.json()["usdt_total"] == 42
        assert c.get("/api/settings").json()["api_validated_at"] is not None

        # Rotating the key resets validation and again needs confirmation.
        assert c.put("/api/settings", json={"api_key": "otherkey9876"}).status_code == 403
        r = c.put("/api/settings", json={"api_key": "otherkey9876", "confirm_password": "abcd1234"})
        assert r.status_code == 200 and r.json()["api_validated_at"] is None
        assert r.json()["api_key_fingerprint"] == "…9876"

        # With 2FA on, the password no longer suffices — a live code is required.
        secret = c.post("/api/auth/2fa/setup").json()["secret"]
        assert c.post("/api/auth/2fa/enable", json={"code": totp_mod.code_at(secret)}).status_code == 200
        assert c.put("/api/settings", json={"api_key": "thirdkey5555",
                                            "confirm_password": "abcd1234"}).status_code == 403
        r = c.put("/api/settings", json={"api_key": "thirdkey5555",
                                         "confirm_code": totp_mod.code_at(secret)})
        assert r.status_code == 200, r.text
        assert r.json()["api_key_fingerprint"] == "…5555"


def test_security_multifernet_legacy_fallback(monkeypatch):
    """Keys encrypted under the legacy secret-derived key must still decrypt
    after a dedicated ENCRYPTION_KEY is configured (MultiFernet)."""
    import security as sec
    from cryptography.fernet import Fernet

    legacy = Fernet(sec._derive_key("test-secret-key"))
    token = legacy.encrypt(b"old-key-material").decode()
    assert sec.decrypt(token) == "old-key-material"

    # Simulate production: a dedicated ENCRYPTION_KEY is now configured.
    # New writes use it; legacy ciphertext must still decrypt.
    monkeypatch.setattr(settings, "encryption_key", "brand-new-master-key")
    monkeypatch.setattr(sec, "_FERNET", sec._build_fernet())
    assert sec.decrypt(token) == "old-key-material"
    fresh = sec.encrypt("new-key-material")
    assert Fernet(sec._derive_key("brand-new-master-key")).decrypt(fresh.encode()) == b"new-key-material"

    assert sec.decrypt("not-a-token") == ""
    assert sec.fingerprint("testkey1234") == "…1234"
    assert sec.fingerprint("") == ""


def test_pro_pricing_is_one_euro_per_year():
    """Pro is pitched at €1/year — 'as cheap as a coffee'."""
    import subscriptions

    u = User(email="price@example.com", hashed_password="x")
    summary = subscriptions.subscription_summary(u)
    assert summary["price_eur"] == 1.0
    assert summary["currency"] == "EUR"
    assert summary["period"] == "year"
    assert "price_usd" not in summary


def test_autolearn_exit_adjustments_and_cooldown():
    """Autolearn must actually change parameters: profitable bots get a
    trailing stop + TP ladder, losers get wider stops/quicker targets, stale
    adjustments clear, and 5 straight losses trigger a cooldown."""
    from autolearn import AutoLearner

    al = AutoLearner.__new__(AutoLearner)
    al.performance, al.adjustments = {}, {}
    al._save_state = lambda: None

    # Stale adjustments are cleared when no rule fires anymore.
    al.adjustments["b"] = {"old": True}
    al.record_outcome("b", "dip", 1.0)
    assert "b" not in al.adjustments

    # 20 alternating trades: pf = 100/40 = 2.5, avg_win 10 >= 1.2 * avg_loss 4.
    for i in range(20):
        al.record_outcome("b", "dip", 10.0 if i % 2 == 0 else -4.0)
    adj = al.adjustments["b"]
    assert adj["trail_pct"] == 3.0 and len(adj["tp_ladder"]) == 3
    params = al.get_adjusted_params("b", PRESETS["dip"].to_dict())
    assert params["trailing_stop_pct"] == 3.0 and params["_tp_ladder"]
    assert params["stop_atr"] < PRESETS["dip"].stop_atr   # 0.9x multiplier
    assert params["take_atr"] > 0 or PRESETS["dip"].take_atr == 0

    # Five straight losses -> cooldown blocks new entries for a window.
    for _ in range(5):
        al.record_outcome("b", "dip", -1.0)
    assert al.is_cooled_down("b")

    # A losing bot gets defensive exit params instead.
    al2 = AutoLearner.__new__(AutoLearner)
    al2.performance, al2.adjustments = {}, {}
    al2._save_state = lambda: None
    for _ in range(20):
        al2.record_outcome("b", "dip", -5.0)
    adj2 = al2.adjustments["b"]
    assert adj2["stop_mult"] == 1.15 and adj2["take_mult"] == 0.85
    assert "position_reduction" in adj2
    params2 = al2.get_adjusted_params("b", PRESETS["dip"].to_dict())
    assert params2["_position_multiplier"] == 0.5
    assert params2["stop_atr"] > PRESETS["dip"].stop_atr


def test_tp_ladder_partial_exits_paper_only():
    """TP1/TP2/TP3 ladder banks fractions on the way up, moves the stop to
    breakeven after TP1, and the remainder exits on the normal stop."""
    import json

    async def go():
        async with await fresh_session(9004) as s:
            st = settings_row(9004)
            t = Trade(user_id=9004, bot="x", symbol="BTC/USDT", side="buy", amount=1.0,
                      price=100.0, mode="paper", status="open", strategy="dip",
                      stop_price=90.0,
                      params_json=json.dumps(PRESETS["dip"].to_dict()),
                      tp_levels=json.dumps([
                          {"price": 110.0, "qty": 0.3, "hit": False},
                          {"price": 120.0, "qty": 0.3, "hit": False},
                          {"price": 130.0, "qty": 0.2, "hit": False}]),
                      created_at=datetime.now(timezone.utc))
            s.add(t)
            await s.commit()

            async def candles(sym, tf):
                return bars(dip_closes())

            await trader.manage_exits(s, st, price(105.0), candles)
            await s.refresh(t)
            assert t.amount == 1.0 and t.stop_price == 90.0

            await trader.manage_exits(s, st, price(111.0), candles)
            await s.refresh(t)
            assert t.amount == pytest.approx(0.7) and t.pnl > 0
            assert t.stop_price == 100.0          # breakeven after TP1

            await trader.manage_exits(s, st, price(121.0), candles)
            await s.refresh(t)
            assert t.amount == pytest.approx(0.4)

            done = await trader.manage_exits(s, st, price(99.0), candles)
            assert done and done[0].status == "closed"
            assert done[0].exit_reason == "stop" and done[0].pnl > 0
    run(go())


def test_enter_stores_params_and_tp_ladder():
    """Bot entries persist the effective params + paper TP ladder so exits
    follow the same autolearn-adjusted rules."""
    import json

    async def go():
        async with await fresh_session(9005) as s:
            st = settings_row(105)
            bot = get_bot("arimasna22")
            data = bars(dip_closes())
            now = data[-1]["ts"] + DAY + 60_000
            params = PRESETS["dip"]
            sigs = bot.signals({"BTC/USDT": data}, ["BTC/USDT"], params=params)
            assert len(sigs) == 1
            opened = await trader.enter(
                s, st, bot, sigs, price(170), "paper", now_ms=now,
                adj={"_position_multiplier": 0.5,
                     "_tp_ladder": [{"mult": 1.0, "frac": 0.5}, {"mult": 2.0, "frac": 0.3}]},
                params=params)
            assert len(opened) == 1
            t = opened[0]
            assert t.mode == "paper" and t.tp_levels
            levels = json.loads(t.tp_levels)
            assert len(levels) == 2 and all(l["hit"] is False for l in levels)
            assert levels[0]["price"] > 170 and levels[1]["price"] > levels[0]["price"]
            assert sum(l["qty"] for l in levels) == pytest.approx(t.amount * 0.8)
            assert json.loads(t.params_json)["kind"] == "pullback"
    run(go())


def test_manual_crypto_payment_flow(monkeypatch):
    """Manual rail: order gets wallet address + unique amount + memo, txid
    submission moves it to 'submitted', and admin confirm grants Pro."""
    import payments
    from database import PaymentOrder

    monkeypatch.setattr(settings, "payment_wallets",
                        "BTC=bc1qtest,USDT_TRC20=TTestAddr")
    monkeypatch.setattr(settings, "payment_admin_token", "admintok")
    monkeypatch.setattr(settings, "pro_price_usd", 1.10)

    async def go():
        async with await fresh_session(9010) as s:
            u = await s.get(User, 9010)
            order = await payments.create_order(s, u, "manual", "USDT_TRC20")
            await s.commit()
            assert order.address == "TTestAddr"
            assert order.amount_crypto and 1.10 <= order.amount_crypto <= 2.10
            assert order.memo == f"ARIMA-{order.id}"
            assert order.expires_at is not None

            order.txid = "0xabc123"
            order.status = "submitted"
            await s.commit()

            payments.mark_paid(order, u)
            await s.commit()
            assert order.status == "paid" and u.is_pro
            summary = subscriptions_summary(u)
            assert summary["is_pro"]
    run(go())


def subscriptions_summary(u):
    import subscriptions
    return subscriptions.subscription_summary(u)


def test_manual_order_rejects_unknown_coin(monkeypatch):
    import payments

    monkeypatch.setattr(settings, "payment_wallets", "BTC=bc1qtest")

    async def go():
        async with await fresh_session(9011) as s:
            u = await s.get(User, 9011)
            with pytest.raises(ValueError):
                await payments.create_order(s, u, "manual", "DOGE")
    run(go())


def test_nowpayments_signature_verification(monkeypatch):
    import json as _json

    import payments

    secret = "ipn_secret_123"
    monkeypatch.setattr(settings, "nowpayments_api_key", "key")
    monkeypatch.setattr(settings, "nowpayments_ipn_secret", secret)

    body = _json.dumps({"payment_status": "finished", "order_id": "7", "price_amount": 1.5},
                       sort_keys=True, separators=(",", ":")).encode()
    import hashlib, hmac as _hmac
    sig = _hmac.new(secret.encode(), body, hashlib.sha512).hexdigest()
    assert payments.verify_nowpayments_signature(body, sig)
    assert not payments.verify_nowpayments_signature(body, "bad")
    assert not payments.verify_nowpayments_signature(body, "")


def test_available_methods_reflects_config(monkeypatch):
    import payments

    for attr in ("payment_wallets", "nowpayments_api_key", "btcpay_host",
                 "btcpay_api_key", "btcpay_store_id", "payment_admin_token"):
        monkeypatch.setattr(settings, attr, "" if attr != "payment_admin_token" else None)
    m = payments.available_methods()
    assert m["manual_coins"] == [] and not m["nowpayments"] and not m["btcpay"]

    monkeypatch.setattr(settings, "payment_wallets", "BTC=bc1q,USDT_TRC20=T")
    monkeypatch.setattr(settings, "nowpayments_api_key", "k")
    monkeypatch.setattr(settings, "btcpay_host", "https://pay.example.com")
    monkeypatch.setattr(settings, "btcpay_api_key", "k")
    monkeypatch.setattr(settings, "btcpay_store_id", "s")
    monkeypatch.setattr(settings, "payment_admin_token", "t")
    m = payments.available_methods()
    assert m["manual_coins"] == ["BTC", "USDT_TRC20"]
    assert m["nowpayments"] and m["btcpay"] and m["admin_confirm"]
