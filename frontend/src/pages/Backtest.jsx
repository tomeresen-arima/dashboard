import React, { useState } from "react";
import { api } from "../api.js";
import { usePolling } from "../usePolling.js";
import { COINS, Card, LineChart, Stat, coin, pct, px, tone } from "../ui.jsx";
import { useT } from "../i18n/index.jsx";

const day = (ts) => new Date(ts).toISOString().slice(0, 10);

export default function BacktestPage({ authed, showToast }) {
  const t = useT();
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
      if (showToast) showToast(t("Backtest completed successfully"), "success", t("Backtest Complete"));
    } catch (e) {
      setErr(e.message);
      if (showToast) showToast(e.message, "error", t("Backtest Error"));
    }
    setBusy(false);
  }

  return (
    <div className="grid">
      <Card title={t("Backtest a strategy")} wide>
        <form className="inline-form" onSubmit={run}>
          <label>{t("Strategy")}
            <select value={form.bot} onChange={set("bot")}>
              {(bots || []).map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
            </select>
          </label>
          <label>{t("Coin")}
            <select value={form.symbol} onChange={set("symbol")}>
              {COINS.map((s) => <option key={s} value={s}>{coin(s)}</option>)}
            </select>
          </label>
          <label>{t("History")}
            <select value={form.days} onChange={set("days")}>
              <option value={365}>{t("1 year")}</option><option value={730}>{t("2 years")}</option>
              <option value={1095}>{t("3 years")}</option><option value={1825}>{t("5 years")}</option>
            </select>
          </label>
          <label>{t("Round-trip cost %")}
            <input type="number" step="0.05" min="0" max="2" value={form.fee_pct} onChange={set("fee_pct")} />
          </label>
          <button disabled={busy}>{busy ? t("Running…") : t("Run backtest")}</button>
        </form>
        {err && <p className="error">{err}</p>}
        <p className="muted small">{t("Same rules the bot trades. Past results do not predict future results.")}</p>
      </Card>

      {res && (
        <>
          <div className="stats wide">
            <Stat label={t("Trades")} value={res.trades} note={`${day(res.from_ts)} ${t("to")} ${day(res.to_ts)}`} />
            <Stat label={t("Win rate")} value={pct(res.trades ? res.win_rate : null)} />
            <Stat label={t("Average per trade")} value={pct(res.trades ? res.avg_return : null, 2)} className={tone(res.avg_return)} />
            <Stat label={t("Account change")} value={pct(res.equity_return)} className={tone(res.equity_return)} note={t("risking 1% per trade")} />
            <Stat label={t("Worst drawdown")} value={pct(res.max_drawdown)} />
            <Stat label={t("Buy and hold")} value={pct(res.buy_and_hold)} className={tone(res.buy_and_hold)} note={t("100% invested")} />
          </div>
          {res.trades > 0 && res.trades < 30 && (
            <p className="notice wide">{t("Only {{n}} trades: too few to judge. A high win rate here can be luck.", { n: res.trades })}</p>
          )}
          <Card title={t("Account curve")} wide>
            <LineChart label={t("Backtest account curve")} points={res.equity_curve.map((x) => x[1])} format={(v) => `${v.toFixed(3)}×`} />
          </Card>
          <Card title={t("Latest trades")} wide>
            <div className="scroll">
              <table className="table">
                <thead><tr><th>{t("Entered")}</th><th>{t("Exited")}</th><th>{t("Entry")}</th><th>{t("Exit")}</th><th>{t("Why")}</th><th>{t("Net")}</th></tr></thead>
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
