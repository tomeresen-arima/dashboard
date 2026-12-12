import React, { useState } from "react";
import { api } from "../api.js";
import { usePolling } from "../usePolling.js";
import { COINS, Card, LineChart, Stat, coin, pct, px, tone } from "../ui.jsx";

const day = (ts) => new Date(ts).toISOString().slice(0, 10);

export default function BacktestPage({ authed, showToast }) {
  const { data: bots } = usePolling("/bots", 600000);
  const [form, setForm] = useState({ bot: "arimasna22", symbol: "BTC/USDT", days: 730, fee_pct: 0.25 });
  const [res, setRes] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  async function run(e) {
    e.preventDefault();
    setBusy(true); setErr(""); setRes(null);
    try {
      setRes(await api("/bots/backtest", {
        method: "POST",
        body: JSON.stringify({ ...form, days: Number(form.days), fee_pct: Number(form.fee_pct) }),
      }));
      if (showToast) showToast("Backtest completed successfully", "success", "Backtest Complete");
    } catch (e) {
      setErr(e.message);
      if (showToast) showToast(e.message, "error", "Backtest Error");
    }
    setBusy(false);
  }

  return (
    <div className="grid">
      <Card title="Backtest a strategy" wide>
        <form className="inline-form" onSubmit={run}>
          <label>Strategy
            <select value={form.bot} onChange={set("bot")}>
              {(bots || []).map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
            </select>
          </label>
          <label>Coin
            <select value={form.symbol} onChange={set("symbol")}>
              {COINS.map((s) => <option key={s} value={s}>{coin(s)}</option>)}
            </select>
          </label>
          <label>History
            <select value={form.days} onChange={set("days")}>
              <option value={365}>1 year</option><option value={730}>2 years</option>
              <option value={1095}>3 years</option><option value={1825}>5 years</option>
            </select>
          </label>
          <label>Round-trip cost %
            <input type="number" step="0.05" min="0" max="2" value={form.fee_pct} onChange={set("fee_pct")} />
          </label>
          <button disabled={busy}>{busy ? "Running…" : "Run backtest"}</button>
        </form>
        {err && <p className="error">{err}</p>}
        <p className="muted small">Same rules the bot trades. Past results do not predict future results.</p>
      </Card>

      {res && (
        <>
          <div className="stats wide">
            <Stat label="Trades" value={res.trades} note={`${day(res.from_ts)} to ${day(res.to_ts)}`} />
            <Stat label="Win rate" value={pct(res.trades ? res.win_rate : null)} />
            <Stat label="Average per trade" value={pct(res.trades ? res.avg_return : null, 2)} className={tone(res.avg_return)} />
            <Stat label="Account change" value={pct(res.equity_return)} className={tone(res.equity_return)} note="risking 1% per trade" />
            <Stat label="Worst drawdown" value={pct(res.max_drawdown)} />
            <Stat label="Buy and hold" value={pct(res.buy_and_hold)} className={tone(res.buy_and_hold)} note="100% invested" />
          </div>
          {res.trades > 0 && res.trades < 30 && (
            <p className="notice wide">Only {res.trades} trades: too few to judge. A high win rate here can be luck.</p>
          )}
          <Card title="Account curve" wide>
            <LineChart label="Backtest account curve" points={res.equity_curve.map((x) => x[1])} format={(v) => `${v.toFixed(3)}×`} />
          </Card>
          <Card title="Latest trades" wide>
            <div className="scroll">
              <table className="table">
                <thead><tr><th>Entered</th><th>Exited</th><th>Entry</th><th>Exit</th><th>Why</th><th>Net</th></tr></thead>
                <tbody>
                  {res.recent.map((t) => (
                    <tr key={t.entry_ts}>
                      <td>{day(t.entry_ts)}</td><td>{day(t.exit_ts)}</td><td>{px(t.entry)}</td><td>{px(t.exit)}</td>
                      <td>{t.reason}</td><td className={tone(t.ret)}>{pct(t.ret, 2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </>
      )}
    </div>
  );
}
