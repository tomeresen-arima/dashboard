"""Backtester using the same rules as the live bot.

Conservative assumptions: signals on a candle close fill at the NEXT open; if
stop and take-profit are both inside one candle the stop wins; gaps through the
stop fill at the open; costs are charged on every trade.

CLI:  python backtest.py candles.csv --preset steady
      (CSV columns: ts,open,high,low,close,volume ; oldest first)
"""
from __future__ import annotations

from strategy import Prepared, StrategyParams


def simulate(candles: list[dict], p: StrategyParams, cost: float = 0.0025,
             start_ts: int = 0, end_ts: int | None = None) -> list[dict]:
    """One position at a time. `ret` is the net return on the position."""
    s = Prepared(candles, p)
    trades: list[dict] = []
    pos = None
    for i in range(len(candles) - 1):
        bar = candles[i]
        if pos:
            exit_price = reason = None
            if bar["low"] <= pos["stop"]:
                exit_price, reason = min(bar["open"], pos["stop"]), "stop"
            elif pos["take"] and bar["high"] >= pos["take"]:
                exit_price, reason = max(bar["open"], pos["take"]), "take"
            elif s.exit_signal(i):
                exit_price, reason = candles[i + 1]["open"], "signal"
            elif i - pos["i"] + 1 >= p.max_bars:
                exit_price, reason = candles[i + 1]["open"], "time"
            if reason:
                trades.append({
                    "entry_ts": pos["ts"], "exit_ts": candles[i + 1]["ts"],
                    "entry": pos["price"], "exit": exit_price, "reason": reason,
                    "ret": exit_price / pos["price"] - 1.0 - cost,
                    "risk": 1.0 - pos["stop"] / pos["price"],
                })
                pos = None
            continue
        nxt = candles[i + 1]
        if nxt["ts"] < start_ts or (end_ts is not None and nxt["ts"] >= end_ts):
            continue
        if s.entry(i):
            price = nxt["open"]
            stop, take = s.levels(i, price)
            pos = {"i": i + 1, "ts": nxt["ts"], "price": price, "stop": stop, "take": take}
    return trades


def summarize(trades: list[dict], risk_per_trade: float = 0.01,
              max_position: float = 0.25) -> dict:
    """Stats, plus an equity curve that risks a fixed fraction per trade."""
    n = len(trades)
    if not n:
        return {"trades": 0, "win_rate": 0.0, "avg_return": 0.0, "profit_factor": None,
                "avg_win": 0.0, "avg_loss": 0.0, "equity_return": 0.0,
                "max_drawdown": 0.0, "equity_curve": []}
    rets = [t["ret"] for t in trades]
    wins = [r for r in rets if r > 0]
    losses = [r for r in rets if r <= 0]
    equity, peak, dd, curve = 1.0, 1.0, 0.0, []
    for t in sorted(trades, key=lambda x: x["exit_ts"]):
        size = min(max_position, risk_per_trade / max(t["risk"], 1e-4))
        equity *= 1.0 + size * t["ret"]
        peak = max(peak, equity)
        dd = max(dd, 1.0 - equity / peak)
        curve.append([t["exit_ts"], round(equity, 5)])
    gross_loss = -sum(losses)
    return {
        "trades": n,
        "win_rate": len(wins) / n,
        "avg_return": sum(rets) / n,
        "profit_factor": sum(wins) / gross_loss if gross_loss > 0 else None,
        "avg_win": sum(wins) / len(wins) if wins else 0.0,
        "avg_loss": sum(losses) / len(losses) if losses else 0.0,
        "equity_return": equity - 1.0,
        "max_drawdown": dd,
        "equity_curve": curve,
    }


def main() -> None:
    import argparse
    import csv

    from presets import PRESETS

    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--preset", default="steady", choices=sorted(PRESETS))
    ap.add_argument("--cost", type=float, default=0.0025)
    a = ap.parse_args()
    with open(a.csv) as fh:
        candles = [{k: float(v) for k, v in row.items()} for row in csv.DictReader(fh)]
    stats = summarize(simulate(candles, PRESETS[a.preset], a.cost))
    stats.pop("equity_curve")
    for k, v in stats.items():
        print(f"{k:>14}: {v}")


if __name__ == "__main__":
    main()
