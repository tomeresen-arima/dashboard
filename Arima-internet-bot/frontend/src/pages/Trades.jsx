import React, { useState } from "react";
import { usePolling } from "../usePolling.js";
import { api } from "../api.js";
import { coin, signed, usd } from "../format.js";

export default function TradesPage() {
  const { data: trades, error, refresh } = usePolling("/trades", 6000);
  const { data: prices } = usePolling("/market/prices", 10000);
  const { data: settings } = usePolling("/settings", 30000);
  const [symbol, setSymbol] = useState("BTC/USDT");
  const [side, setSide] = useState("buy");
  const [amount, setAmount] = useState("0.001");
  const [msg, setMsg] = useState({ text: "", ok: true });
  const [busy, setBusy] = useState(false);
  const [closing, setClosing] = useState(null);
  const [filterStatus, setFilterStatus] = useState("all");
  const [filterBot, setFilterBot] = useState("all");

  const isLive = settings?.live_trading;
  const current = prices?.find((p) => p.symbol === symbol);
  const qty = Number(amount);
  const notional = current && qty > 0 ? current.price * qty : null;

  async function place(e) {
    e.preventDefault();
    if (!(qty > 0)) {
      setMsg({ text: "Enter an amount greater than 0.", ok: false });
      return;
    }
    if (isLive && !window.confirm(`Place a LIVE ${side} order for ${qty} ${coin(symbol)}?`)) {
      return;
    }
    setBusy(true);
    setMsg({ text: "", ok: true });
    try {
      await api("/trades", {
        method: "POST",
        body: JSON.stringify({ symbol, side, amount: qty }),
      });
      setMsg({ text: "Order placed.", ok: true });
      refresh();
    } catch (e) {
      setMsg({ text: e.message, ok: false });
    } finally {
      setBusy(false);
    }
  }

  async function close(id) {
    setClosing(id);
    try {
      await api(`/trades/${id}/close`, { method: "POST" });
      refresh();
    } catch (e) {
      setMsg({ text: e.message, ok: false });
    } finally {
      setClosing(null);
    }
  }

  const filtered = (trades || []).filter(
    (t) =>
      (filterStatus === "all" || t.status === filterStatus) &&
      (filterBot === "all" || t.bot === filterBot)
  );
  const bots = [...new Set((trades || []).map((t) => t.bot))];
  const symbols = prices?.length ? prices.map((p) => p.symbol) : [symbol];

  return (
    <div className="dash">
      <div className="page-head">
        <div>
          <h1>Trades</h1>
          <p className="muted">
            Mode:{" "}
            <span className={`mode ${isLive ? "live" : ""}`}>
              {settings ? (isLive ? "Live (real orders)" : "Paper (simulated)") : "…"}
            </span>
          </p>
        </div>
      </div>

      <div className="grid trades-grid">
        <form className="card" onSubmit={place}>
          <h2>New order</h2>
          <div className="segmented" role="radiogroup" aria-label="Side">
            {["buy", "sell"].map((s) => (
              <button
                key={s}
                type="button"
                role="radio"
                aria-checked={side === s}
                className={side === s ? `on ${s}` : ""}
                onClick={() => setSide(s)}
              >
                {s === "buy" ? "Buy / Long" : "Sell / Short"}
              </button>
            ))}
          </div>
          <label>
            Coin
            <select value={symbol} onChange={(e) => setSymbol(e.target.value)}>
              {symbols.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </label>
          <label>
            Amount ({coin(symbol)})
            <input
              type="number"
              inputMode="decimal"
              min="0"
              step="any"
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
              required
            />
          </label>
          <dl className="facts">
            <div>
              <dt>Market price</dt>
              <dd className="mono">{current ? usd(current.price) : "—"}</dd>
            </div>
            <div>
              <dt>Order value</dt>
              <dd className="mono">{notional != null ? usd(notional) : "—"}</dd>
            </div>
            <div>
              <dt>Leverage</dt>
              <dd className="mono">{settings ? `${settings.leverage}x` : "—"}</dd>
            </div>
          </dl>
          <button className={`btn block ${side}`} type="submit" disabled={busy}>
            {busy ? "Placing…" : `Place ${side} order`}
          </button>
          {msg.text && (
            <p className={msg.ok ? "success small" : "error small"} role="status">
              {msg.text}
            </p>
          )}
        </form>

        <section className="card span2">
          <div className="card-head">
            <h2>History</h2>
            <div className="row">
              <label className="inline">
                <span className="sr-only">Filter by status</span>
                <select value={filterStatus} onChange={(e) => setFilterStatus(e.target.value)}>
                  <option value="all">All statuses</option>
                  <option value="open">Open</option>
                  <option value="closed">Closed</option>
                </select>
              </label>
              <label className="inline">
                <span className="sr-only">Filter by bot</span>
                <select value={filterBot} onChange={(e) => setFilterBot(e.target.value)}>
                  <option value="all">All bots</option>
                  {bots.map((b) => (
                    <option key={b} value={b}>
                      {b}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          </div>
          {error && <p className="error">{error}</p>}
          {filtered.length ? (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th scope="col">Coin</th>
                    <th scope="col">Side</th>
                    <th scope="col" className="num">Amount</th>
                    <th scope="col" className="num">Entry</th>
                    <th scope="col" className="num">Lev</th>
                    <th scope="col">Bot</th>
                    <th scope="col">Mode</th>
                    <th scope="col" className="num">PnL</th>
                    <th scope="col">
                      <span className="sr-only">Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.map((t) => (
                    <tr key={t.id}>
                      <td className="strong">{coin(t.symbol)}</td>
                      <td>
                        <span className={`pill ${t.side}`}>{t.side}</span>
                      </td>
                      <td className="num mono">{t.amount.toPrecision(4)}</td>
                      <td className="num mono">{usd(t.price)}</td>
                      <td className="num mono">{t.leverage}x</td>
                      <td className="muted">{t.bot}</td>
                      <td>
                        <span className={`mode ${t.mode === "live" ? "live" : ""}`}>{t.mode}</span>
                      </td>
                      <td className={`num mono ${t.status === "open" ? "muted" : t.pnl >= 0 ? "up" : "down"}`}>
                        {t.status === "open" ? "open" : signed(t.pnl)}
                      </td>
                      <td className="num">
                        {t.status === "open" && (
                          <button
                            type="button"
                            className="btn ghost sm"
                            onClick={() => close(t.id)}
                            disabled={closing === t.id}
                          >
                            {closing === t.id ? "Closing…" : "Close"}
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="muted">{trades ? "No trades match." : "Loading…"}</p>
          )}
        </section>
      </div>
    </div>
  );
}
