import React, { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { usePolling } from "../usePolling.js";
import { Card, Confirm, LineChart, Stat, PieChart, coin, money, pct, px, tone, when } from "../ui.jsx";

export default function Dashboard({ authed, showToast, addNotification }) {
  const status = usePolling(authed ? "/bots/status" : null, 10000);
  const mode = status.data?.mode || "paper";
  const perf = usePolling(authed ? `/bots/performance?mode=${mode}` : null, 8000);
  const open = usePolling(authed ? "/trades?status=open&limit=50" : null, 6000);
  const { data: prices } = usePolling("/market/prices", 6000);
  const { data: sentiment } = usePolling("/market/sentiment", 15000);
  const { data: signals } = usePolling(authed ? "/bots/my-signals" : "/bots/signals", 10000);
  const { data: news } = usePolling("/market/news", 60000);
  const { data: regime } = usePolling(authed ? "/bots/market-regime" : null, 30000);
  const { data: cryptoScreener } = usePolling("/screeners/crypto", 30000);
  const { data: mtfSignals } = usePolling("/bots/mtf-signals", 30000);
  const [ask, setAsk] = useState(false);
  const [msg, setMsg] = useState("");

  const s = status.data, p = perf.data;
  const priceOf = Object.fromEntries((prices || []).map((x) => [x.symbol, x.price]));
  const mood = Object.fromEntries((sentiment || []).map((x) => [x.symbol, x]));

  async function act(fn) {
    setMsg("");
    try {
      await fn();
      if (showToast) showToast("Action completed successfully", "success");
      if (addNotification) addNotification("Action completed successfully", "success");
    } catch (e) {
      setMsg(e.message);
      if (showToast) showToast(e.message, "error", "Error");
      if (addNotification) addNotification(e.message, "error");
    }
    status.refresh(); open.refresh(); perf.refresh();
  }
  const toggle = () =>
    act(() => api("/bots/toggle", { method: "POST", body: JSON.stringify({ enabled: !s.enabled }) }));
  const closeAll = () => {
    setAsk(false);
    act(async () => {
      const r = await api("/trades/close-all", { method: "POST" });
      setMsg(r.errors.length ? r.errors.join(" · ") : `Closed ${r.closed} position(s). Bot stopped.`);
    });
  };

  return (
    <div className="grid">
      {!authed && (
        <section className="hero wide">
          <div>
            <span className="tag paper">GUEST MODE</span>
            <h1>Welcome to Arima Trading</h1>
            <p>
              Explore market data, signals, and backtesting. <Link to="#">Login</Link> to enable trading and save your settings.
            </p>
          </div>
          <div className="hero-actions">
            <button onClick={() => document.querySelector('.btn-primary')?.click()}>Login to Trade</button>
          </div>
        </section>
      )}

      {authed && (
        <>
          <section className={`hero wide ${mode}`}>
            <div>
              <span className={`tag ${mode}`}>{mode === "live" ? "LIVE · real money" : "PAPER · simulated"}</span>
              <h1>{s ? s.bot : "Loading…"}</h1>
              {s && (
                <p>
                  {s.enabled ? "Watching" : "Stopped"} · {s.timeframe} candles ·{" "}
                  {s.auto_trade ? "auto-trade on" : <>signals only (<Link to="/settings">turn on auto-trade</Link>)</>}
                </p>
              )}
            </div>
            {s && (
              <div className="hero-actions">
                <button onClick={toggle}>{s.enabled ? "Pause new entries" : "Start bot"}</button>
                <button className="danger" onClick={() => setAsk(true)}>Close all</button>
              </div>
            )}
          </section>
          {msg && <p className="notice wide" role="status">{msg}</p>}

          <div className="stats wide">
            <Stat label={mode === "paper" ? "Paper balance" : "Realized PnL"}
              value={money(mode === "paper" ? p?.balance : p?.realized)} />
            <Stat label="Open PnL" value={money(p?.unrealized, true)} className={tone(p?.unrealized)} />
            <Stat label="Today" value={money(p?.today, true)} className={tone(p?.today)} />
            <Stat label="Win rate" value={pct(p?.win_rate)} note={`${p?.closed_trades ?? 0} closed trades`} />
            <Stat label="Profit factor" value={p?.profit_factor?.toFixed(2) ?? "—"} note="above 1 = profitable" />
          </div>

          {regime && (
            <Card title="Market Regime" wide>
              <div style={{ display: "flex", alignItems: "center", gap: "16px" }}>
                <div style={{
                  padding: "8px 16px",
                  borderRadius: "8px",
                  background: regime.current_regime.includes("bullish") ? "var(--up)" :
                              regime.current_regime.includes("bearish") ? "var(--down)" :
                              "var(--muted)",
                  color: "white",
                  fontWeight: "600",
                  fontSize: "14px",
                }}>
                  {regime.current_regime.replace("_", " ").toUpperCase()}
                </div>
                <div>
                  <p className="muted small">Regime changes: {regime.regime_changes}</p>
                  <Link to="/ml-metrics" className="muted small">View ML Metrics →</Link>
                </div>
              </div>
            </Card>
          )}

          <Card title="Open positions" wide>
            {open.data?.trades.length ? (
              <div className="scroll">
                <table className="table">
                  <thead><tr><th>Coin</th><th>Side</th><th>Entry</th><th>Now</th><th>Stop</th><th>Target</th><th>Change</th><th>Mode</th><th></th></tr></thead>
                  <tbody>
                    {open.data.trades.map((t) => {
                      const now = priceOf[t.symbol];
                      const chg = now ? (now / t.price - 1) * (t.side === "buy" ? 1 : -1) : null;
                      return (
                        <tr key={t.id}>
                          <td><b>{coin(t.symbol)}</b></td>
                          <td><span className={`pill ${t.side}`}>{t.side}</span></td>
                          <td>{px(t.price)}</td><td>{px(now)}</td>
                          <td>{px(t.stop_price)}</td><td>{px(t.take_price)}</td>
                          <td className={tone(chg)}>{pct(chg, 2)}</td>
                          <td>{t.mode}</td>
                          <td><button className="linklike" onClick={() => act(() => api(`/trades/${t.id}/close`, { method: "POST" }))}>Close</button></td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            ) : <p className="empty">No open positions. Daily strategies often wait several days for a setup.</p>}
          </Card>

          <Card title={`Equity curve (${mode})`}>
            <LineChart label="Equity curve" points={p?.equity_curve.map((x) => x[1])} format={(v) => money(v)} />
          </Card>

          {open.data?.trades.length > 0 && (
            <Card title="Portfolio Allocation">
              <PieChart
                data={open.data.trades.map((t) => {
                  const now = priceOf[t.symbol] || t.price;
                  const value = t.amount * now;
                  return {
                    label: t.symbol.replace("/USDT", ""),
                    value: value,
                    color: t.symbol === "BTC/USDT" ? "#f7931a" :
                           t.symbol === "ETH/USDT" ? "#627eea" :
                           t.symbol === "SOL/USDT" ? "#00ffa3" :
                           t.symbol === "BNB/USDT" ? "#f3ba2f" :
                           t.symbol === "XRP/USDT" ? "#23292f" :
                           "#5b9fff",
                  };
                })}
                size={150}
              />
            </Card>
          )}
        </>
      )}

      <Card title="Signals">
        {signals?.length ? (
          <ul className="list">
            {signals.slice(0, 6).map((x, i) => (
              <li key={i}>
                <span className={`pill ${x.side}`}>{x.side}</span><b>{coin(x.symbol)}</b>
                <span className="muted grow">{x.reason}</span><span className="muted">{when(x.timestamp)}</span>
              </li>
            ))}
          </ul>
        ) : <p className="empty">No entry setup on the latest closed candle.</p>}
      </Card>

      <Card title="Market" wide>
        {prices?.length ? (
          <div className="scroll">
            <table className="table">
              <thead><tr><th>Coin</th><th>Price</th><th>24h</th><th>Sentiment</th></tr></thead>
              <tbody>
                {prices.map((x) => (
                  <tr key={x.symbol}>
                    <td><b>{coin(x.symbol)}</b></td><td>${px(x.price)}</td>
                    <td className={tone(x.change_24h)}>{x.change_24h > 0 ? "+" : ""}{x.change_24h.toFixed(2)}%</td>
                    <td>{mood[x.symbol] && <span className={`badge ${mood[x.symbol].label}`}>{mood[x.symbol].label}</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <p className="empty">Waiting for exchange prices…</p>}
      </Card>

      <Card title="News" wide>
        {news?.length ? (
          <ul className="list">
            {news.slice(0, 8).map((n, i) => (
              <li key={i}>
                <a className="grow" href={/^https?:\/\//.test(n.url) ? n.url : undefined} target="_blank" rel="noreferrer">{n.title}</a>
                <span className="muted">{n.source}</span>
              </li>
            ))}
          </ul>
        ) : <p className="empty">No headlines right now.</p>}
      </Card>

      {/* Crypto Screener Preview */}
      <Card title="Crypto Screener">
        {cryptoScreener?.results?.length ? (
          <div>
            {cryptoScreener.results.slice(0, 4).map((r) => (
              <div key={r.symbol} style={{ display: "flex", justifyContent: "space-between", padding: "6px 0", borderBottom: "1px solid var(--border)" }}>
                <span><strong>{r.symbol.replace("/USDT", "")}</strong></span>
                <span>
                  {r.signals.map((s) => (
                    <span key={s} className="pill buy" style={{ marginRight: 4, fontSize: 10 }}>{s}</span>
                  ))}
                </span>
                <span className={r.change_24h >= 0 ? "up" : "down"}>
                  {r.change_24h >= 0 ? "+" : ""}{r.change_24h?.toFixed(1)}%
                </span>
              </div>
            ))}
            <Link to="/screeners" className="muted small" style={{ display: "block", marginTop: 8 }}>View all →</Link>
          </div>
        ) : <p className="empty">Scanning for breakouts…</p>}
      </Card>

      {/* Multi-Timeframe Signals */}
      <Card title="MTF Signals">
        {mtfSignals?.results?.length ? (
          <div>
            {mtfSignals.results.slice(0, 4).map((r) => (
              <div key={r.symbol} style={{ display: "flex", justifyContent: "space-between", padding: "6px 0", borderBottom: "1px solid var(--border)" }}>
                <span><strong>{r.symbol.replace("/USDT", "")}</strong></span>
                <span className={`pill ${r.signal.includes("BUY") ? "buy" : r.signal.includes("SELL") ? "sell" : ""}`}>
                  {r.signal}
                </span>
                <span className="muted small">
                  {r.confluence.bullish}↑ {r.confluence.bearish}↓
                </span>
              </div>
            ))}
            <Link to="/analytics" className="muted small" style={{ display: "block", marginTop: 8 }}>Full analysis →</Link>
          </div>
        ) : <p className="empty">Loading MTF signals…</p>}
      </Card>

      {ask && (
        <Confirm title="Close all positions?" danger yes="Close all" onNo={() => setAsk(false)} onYes={closeAll}>
          This stops the bot and closes every open position at the market price.
        </Confirm>
      )}
    </div>
  );
}
