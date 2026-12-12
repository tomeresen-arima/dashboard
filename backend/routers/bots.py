from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

import bot_manager
import history
import trader
from backtest import simulate, summarize
from bots import SYMBOLS, get_bot, list_bots
from database import UserSettings, get_session
from deps import get_current_user, get_or_create_settings, verify_csrf
from ratelimit import allow
from schemas import BotInfo, Signal
from strategy import TIMEFRAME_MS

router = APIRouter(prefix="/api/bots", tags=["bots"])


@router.get("", response_model=list[BotInfo])
async def bots():
    return [BotInfo(**b) for b in list_bots()]


@router.get("/signals", response_model=list[Signal])
async def live_signals():
    return [Signal(**s) for s in bot_manager.get_global_signals(30)]


@router.get("/my-signals", response_model=list[Signal])
async def my_signals(user=Depends(get_current_user)):
    signals = bot_manager.get_user_signals(user.id)
    return [Signal(**s) for s in signals[::-1]]


@router.get("/performance")
async def performance(
    mode: str = "paper",
    st: UserSettings = Depends(get_or_create_settings),
    session: AsyncSession = Depends(get_session),
):
    """Win rate and PnL from CLOSED trades; paper and live kept separate."""
    import feeds

    mode = "live" if mode == "live" else "paper"
    snap = await feeds.get_market_snapshot()
    a = await trader.account(session, st.user_id, st, mode, snap["prices"])
    closed = sorted(a["closed"], key=lambda t: (t.closed_at or t.created_at).isoformat())
    wins = [t.pnl for t in closed if t.pnl > 0]
    losses = [t.pnl for t in closed if t.pnl <= 0]
    running, curve = (st.paper_balance if mode == "paper" else 0.0), []
    for t in closed:
        running += t.pnl
        curve.append([(t.closed_at or t.created_at).isoformat(), round(running, 4)])
    by_bot: dict[str, dict] = {}
    for t in closed:
        b = by_bot.setdefault(t.bot, {"trades": 0, "wins": 0, "pnl": 0.0})
        b["trades"] += 1
        b["wins"] += t.pnl > 0
        b["pnl"] += t.pnl
    gross_loss = -sum(losses)
    return {
        "mode": mode,
        "balance": st.paper_balance + a["realized"] if mode == "paper" else None,
        "realized": a["realized"], "unrealized": a["unrealized"], "today": a["today"],
        "open_positions": len(a["open"]), "closed_trades": len(closed),
        "win_rate": len(wins) / len(closed) if closed else None,
        "profit_factor": sum(wins) / gross_loss if gross_loss > 0 else None,
        "avg_win": sum(wins) / len(wins) if wins else None,
        "avg_loss": sum(losses) / len(losses) if losses else None,
        "equity_curve": curve, "by_bot": by_bot,
    }


class ToggleRequest(BaseModel):
    enabled: bool


@router.get("/status")
async def bot_status(st: UserSettings = Depends(get_or_create_settings)):
    bot = get_bot(st.active_bot)
    return {
        "enabled": st.bot_enabled, "auto_trade": st.auto_trade,
        "mode": "live" if st.live_trading else "paper",
        "bot": bot.name if bot else st.active_bot,
        "timeframe": bot.timeframe if bot else None,
        "next_check_ms": TIMEFRAME_MS[bot.timeframe] if bot else None,
        "manager": bot_manager.get_manager_status(),
    }


@router.post("/toggle")
async def toggle_bot(
    body: ToggleRequest,
    st: UserSettings = Depends(get_or_create_settings),
    session: AsyncSession = Depends(get_session),
    _csrf=Depends(verify_csrf),
):
    """Stop = no new entries. Stops and targets on open trades stay active."""
    row = await session.get(UserSettings, st.id)
    row.bot_enabled = body.enabled
    await session.commit()
    return {"enabled": body.enabled}


class BacktestRequest(BaseModel):
    bot: str
    symbol: str
    days: int = Field(default=730, ge=90, le=1825)
    fee_pct: float = Field(default=0.25, ge=0, le=2)


@router.post("/backtest")
async def backtest(
    body: BacktestRequest,
    user=Depends(get_current_user),
    _csrf=Depends(verify_csrf),
):
    bot = get_bot(body.bot)
    if bot is None or body.symbol not in SYMBOLS:
        raise HTTPException(status_code=400, detail="Unknown bot or symbol")
    if not allow(f"backtest:{user.id}", limit=10, window_seconds=60):
        raise HTTPException(status_code=429, detail="Too many backtests, wait a minute")
    step = TIMEFRAME_MS[bot.timeframe]
    wanted = body.days * 86_400_000 // step
    bars = await history.candles(body.symbol, bot.timeframe, int(wanted + bot.params.warmup))
    if len(bars) <= bot.params.warmup + 20:
        raise HTTPException(status_code=502, detail="Could not load enough price history")
    start = bars[max(bot.params.warmup, len(bars) - wanted)]["ts"]
    trades = simulate(bars, bot.params, body.fee_pct / 100.0, start_ts=start)
    stats = summarize(trades)
    first = next(b["open"] for b in bars if b["ts"] >= start)
    return {
        **stats, "buy_and_hold": bars[-1]["close"] / first - 1,
        "from_ts": start, "to_ts": bars[-1]["ts"], "recent": trades[-15:][::-1],
    }


@router.get("/portfolio")
async def portfolio_summary(
    user=Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Get portfolio summary with analytics."""
    from sqlalchemy import select
    from database import Trade
    
    # Get all trades
    res = await session.execute(
        select(Trade).where(Trade.user_id == user.id)
    )
    trades = res.scalars().all()
    
    # Calculate metrics
    open_trades = [t for t in trades if t.status == "open"]
    closed_trades = [t for t in trades if t.status == "closed"]
    
    total_pnl = sum(t.pnl for t in closed_trades)
    wins = [t for t in closed_trades if t.pnl > 0]
    losses = [t for t in closed_trades if t.pnl <= 0]
    
    # By symbol
    by_symbol = {}
    for t in trades:
        s = by_symbol.setdefault(t.symbol, {"trades": 0, "open": 0, "pnl": 0.0})
        s["trades"] += 1
        if t.status == "open":
            s["open"] += 1
        s["pnl"] += t.pnl
    
    # By bot
    by_bot = {}
    for t in trades:
        b = by_bot.setdefault(t.bot, {"trades": 0, "wins": 0, "pnl": 0.0})
        b["trades"] += 1
        if t.pnl > 0:
            b["wins"] += 1
        b["pnl"] += t.pnl
    
    return {
        "total_trades": len(trades),
        "open_positions": len(open_trades),
        "closed_trades": len(closed_trades),
        "total_pnl": round(total_pnl, 4),
        "win_rate": len(wins) / len(closed_trades) if closed_trades else None,
        "avg_win": sum(t.pnl for t in wins) / len(wins) if wins else None,
        "avg_loss": sum(t.pnl for t in losses) / len(losses) if losses else None,
        "profit_factor": (sum(t.pnl for t in wins) / abs(sum(t.pnl for t in losses))) if losses else None,
        "by_symbol": by_symbol,
        "by_bot": by_bot,
    }


@router.get("/ml-metrics")
async def ml_metrics():
    """Get ML ensemble performance metrics and model rankings."""
    try:
        ensemble = bot_manager.get_ensemble()
        if ensemble is None:
            return {"error": "Ensemble not initialized"}
        
        metrics = ensemble.get_ensemble_metrics()
        best_model = ensemble.get_best_model()
        rankings = ensemble.get_model_rankings()
        
        return {
            "ensemble": metrics,
            "best_model": best_model,
            "model_rankings": rankings,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    """Get ML ensemble performance metrics and model rankings."""
    try:
        import ml_models
        ensemble = bot_manager.get_ensemble()
        if ensemble is None:
            return {"error": "Ensemble not initialized"}
        
        metrics = ensemble.get_ensemble_metrics()
        best_model = ensemble.get_best_model()
        rankings = ensemble.get_model_rankings()
        
        return {
            "ensemble": metrics,
            "best_model": best_model,
            "model_rankings": rankings,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/market-regime")
async def market_regime():
    """Get current market regime and regime history."""
    try:
        import ml_models
        ensemble = bot_manager.get_ensemble()
        if ensemble is None:
            return {"error": "Ensemble not initialized"}
        
        return {
            "current_regime": ensemble.current_regime,
            "regime_changes": ensemble.regime_changes,
            "regime_history": list(ensemble.regime_history),
            "enable_regime_detection": ensemble.enable_regime_detection,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/autolearn-status")
async def autolearn_status():
    """Get autolearning status and performance."""
    from autolearn import autolearner
    
    perf_data = {}
    for bot_id, perf in autolearner.performance.items():
        perf_data[bot_id] = {
            "preset": perf.preset,
            "total_trades": perf.total_trades,
            "wins": perf.wins,
            "losses": perf.losses,
            "win_rate": round(perf.win_rate * 100, 1),
            "total_pnl": round(perf.total_pnl, 2),
            "profit_factor": round(perf.profit_factor, 2),
            "consecutive_wins": perf.consecutive_wins,
            "consecutive_losses": perf.consecutive_losses,
        }
    
    return {
        "performance": perf_data,
        "adjustments": autolearner.adjustments,
        "best_bot": autolearner.get_best_preset(),
    }


@router.get("/analytics")
async def portfolio_analytics(
    user=Depends(get_current_user),
    st: UserSettings = Depends(get_or_create_settings),
    session: AsyncSession = Depends(get_session),
):
    """Get advanced portfolio analytics: Sharpe, Sortino, Calmar, alpha/beta."""
    from sqlalchemy import select
    from portfolio_analytics import PortfolioAnalytics
    from database import Trade
    
    res = await session.execute(
        select(Trade).where(Trade.user_id == user.id)
    )
    trades = res.scalars().all()
    
    analytics = PortfolioAnalytics(trades, st.paper_balance)
    return analytics.get_full_analytics()


@router.get("/mtf-signals")
async def mtf_signals():
    """Get multi-timeframe aggregated signals."""
    from mtf_signals import multi_timeframe_scan
    results = await multi_timeframe_scan()
    return {"results": results, "count": len(results)}


@router.get("/alerts")
async def get_alerts(user=Depends(get_current_user)):
    """Get user's price alerts."""
    from alerts import alert_manager
    return {"alerts": alert_manager.get_user_alerts(user.id)}


class CreateAlertRequest(BaseModel):
    symbol: str
    condition: str = Field(pattern="^(above|below|crosses_up|crosses_down)$")
    target_price: float = Field(gt=0)
    note: str = ""


@router.post("/alerts")
async def create_alert(
    body: CreateAlertRequest,
    user=Depends(get_current_user),
):
    """Create a price alert."""
    from alerts import alert_manager
    alert = alert_manager.create_alert(
        user.id, body.symbol, body.condition, body.target_price, body.note
    )
    return alert


@router.delete("/alerts/{alert_id}")
async def delete_alert(alert_id: int, user=Depends(get_current_user)):
    """Delete a price alert."""
    from alerts import alert_manager
    if alert_manager.delete_alert(alert_id, user.id):
        return {"deleted": True}
    raise HTTPException(status_code=404, detail="Alert not found")


@router.get("/risk-status")
async def risk_status(
    user=Depends(get_current_user),
    st: UserSettings = Depends(get_or_create_settings),
    session: AsyncSession = Depends(get_session),
):
    """Get current risk management status."""
    from risk_manager import RiskManager
    
    rm = RiskManager(st)
    status = await rm.get_risk_status(session, user.id)
    return status


@router.get("/system-status")
async def system_status():
    """Get overall system health and status."""
    import feeds
    import stock_feed
    
    market_snap = await feeds.get_market_snapshot()
    stock_snap = await stock_feed.get_stock_snapshot()
    
    return {
        "status": "healthy",
        "market": {
            "symbols": len(market_snap.get("market", {})),
            "last_update": market_snap.get("ts"),
        },
        "stocks": {
            "symbols": len(stock_snap),
        },
        "manager": bot_manager.get_manager_status(),
        "ml": {
            "regime": bot_manager.get_ensemble().current_regime,
            "n_outcomes": bot_manager.get_ensemble().n_outcomes,
        },
    }
