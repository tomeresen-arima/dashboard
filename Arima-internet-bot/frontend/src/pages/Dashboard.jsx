import React, { useEffect, useRef, useState } from "react";
import { usePolling } from "../usePolling.js";
import { api } from "../api.js";
import { ago, coin, pct, signed, time, usd } from "../format.js";

const HISTORY = 40;

function Sparkline({ points }) {
  if (!points || points.length < 2) {
    return <span className="muted small">collecting…</span>;
  }
  const w = 112;
  const h = 28;
  const min = Math.min(...points);
  const max = Math.max(...points);
  const range = max - min || 1;
  const d = points
    .map((p, i) => {
      const x = (i / (points.length - 1)) * w;
      const y = h - 2 - ((p - min) / range) * (h - 4);
      return `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
  const up = points[points.length - 1] >= points[0];
  return (
    <svg width={w} height={h} className={`spark ${up ? "up" : "down"}`} aria-hidden="true">
      <path d={d} fill="none" stroke="currentColor" strokeWidth="1.75" />
    </svg>
  );
}

function usePriceHistory(prices) {
  const history = useRef({});
  if (prices) {
    for (const p of prices) {
      const arr = history.current[p.symbol] || [];
      if (arr[arr.length - 1] !== p.price) arr.push(p.price);
      history.current[p.symbol] = arr.slice(-HISTORY);
    }
  }
  return history.current;
}

function Panel({ title, updated, className = "", children, action }) {
  return (
    <section className={`card ${className}`}>
      <div className="card-head">
        <h2>{title}</h2>
        <div className="card-meta">
          {action}
          {updated ? <span className="muted small">{ago(updated)}</span> : null}
        </div>
      </div>
      {children}
    </section>
  );
}

function BotStatus() {
  const [status, setStatus] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  useEffect(() => {
    api("/bots/status").then(setStatus).catch((e) => setErr(e.message));
  }, []);

  async function toggle() {
    setBusy(true);
    setErr("");
    try {
      const next = !status.enabled;
      await api("/bots/toggle", {
        method: "POST",
        body: JSON.stringify({ enabled: next }),
      });
      setStatus({ ...status, enabled: next });
    } catch (e) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Panel title="Bot engine">
      {status ? (
        <div className="stack">
          <div className="row between">
            <span className={`status ${status.enabled ? "on" : "off"}`}>
              <span className="dot" aria-hidden="true" />
              {status.enabled ? "Running" : "Paused"}
            </span>
            <button type="button" className="btn sm" onClick={toggle} disabled={busy}>
              {status.enabled ? "Pause bot" : "Start bot"}
            </button>
          </div>
          <dl className="facts">
            <div>
              <dt>Manager</dt>
              <dd>{status.manager?.running ? "Active" : "Inactive"}</dd>
            </div>
            <div>
              <dt>Signals generated</dt>
              <dd className="mono">{status.manager?.total_signals ?? 0}</dd>
            </div>
          </dl>
        </div>
      ) : (
        <p className="muted">{err || "Loading…"}</p>
      )}
      {status && err && <p className="error">{err}</p>}
    </Panel>
  );
}

export default function Dashboard() {
  const { data: prices, lastUpdate: pricesAt } = usePolling("/market/prices", 6000);
  const { data: sentiment } = usePolling("/market/sentiment", 8000);
  const { data: signals, lastUpdate: signalsAt } = usePolling("/bots/signals", 7000);
  const { data: profit, lastUpdate: profitAt } = usePolling("/bots/profitability", 10000);
  const { data: news, lastUpdate: newsAt } = usePolling("/market/news", 60000);
  const history = usePriceHistory(prices);
  const sentimentBySymbol = Object.fromEntries((sentiment || []).map((s) => [s.symbol, s]));

  const bots = Object.entries(profit?.by_bot || {});
  const totalPnl = bots.reduce((a, [, v]) => a + v.pnl, 0);

  return (
    <div className="dash">
      <div className="page-head">
        <div>
          <h1>Overview</h1>
          <p className="muted">Live market data, bot signals and your results.</p>
        </div>
      </div>

      <div className="grid">
        <Panel title="Markets" updated={pricesAt} className="span2">
          {prices?.length ? (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th scope="col">Coin</th>
                    <th scope="col" className="num">Price</th>
                    <th scope="col" className="num">24h</th>
                    <th scope="col">Sentiment</th>
                    <th scope="col">Session trend</th>
                  </tr>
                </thead>
                <tbody>
                  {prices.map((p) => {
                    const s = sentimentBySymbol[p.symbol];
                    return (
                      <tr key={p.symbol}>
                        <td className="strong">{coin(p.symbol)}</td>
                        <td className="num mono">{usd(p.price)}</td>
                        <td className={`num mono ${p.change_24h >= 0 ? "up" : "down"}`}>
                          {pct(p.change_24h)}
                        </td>
                        <td>
                          {s ? (
                            <span className={`badge ${s.label}`}>
                              {s.label} <span className="mono">{signed(s.score)}</span>
                            </span>
                          ) : (
                            <span className="muted">—</span>
                          )}
                        </td>
                        <td>
                          <Sparkline points={history[p.symbol]} />
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="muted">Loading prices…</p>
          )}
        </Panel>

        <BotStatus />

        <Panel title="Bot performance" updated={profitAt}>
          {bots.length ? (
            <>
              <p className="big mono">
                <span className={totalPnl >= 0 ? "up" : "down"}>{signed(totalPnl)}</span>
                <span className="muted small"> USDT realised</span>
              </p>
              <table className="table compact">
                <thead>
                  <tr>
                    <th scope="col">Bot</th>
                    <th scope="col" className="num">Open</th>
                    <th scope="col" className="num">Closed</th>
                    <th scope="col" className="num">Win</th>
                    <th scope="col" className="num">PnL</th>
                  </tr>
                </thead>
                <tbody>
                  {bots.map(([bot, v]) => (
                    <tr key={bot}>
                      <td className="strong">{bot}</td>
                      <td className="num mono">{v.open ?? 0}</td>
                      <td className="num mono">{v.closed ?? v.trades}</td>
                      <td className="num mono">{(v.win_rate * 100).toFixed(0)}%</td>
                      <td className={`num mono ${v.pnl >= 0 ? "up" : "down"}`}>
                        {signed(v.pnl)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          ) : (
            <p className="muted">No trades yet. Place one on the Trades page or turn on auto-trade.</p>
          )}
        </Panel>

        <Panel title="Live signals" updated={signalsAt}>
          {signals?.length ? (
            <ul className="feed">
              {[...signals].reverse().slice(0, 8).map((s) => (
                <li key={`${s.bot}-${s.symbol}-${s.timestamp}`}>
                  <span className={`pill ${s.side}`}>{s.side}</span>
                  <span className="strong">{coin(s.symbol)}</span>
                  <span className="muted grow">{s.bot}</span>
                  <span className="meter" aria-label={`Strength ${(s.strength * 100).toFixed(0)}%`}>
                    <span style={{ width: `${s.strength * 100}%` }} />
                  </span>
                  <span className="muted small mono">{time(s.timestamp)}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">Waiting for signals. Bots check the market every 15 seconds.</p>
          )}
        </Panel>

        <Panel title="Headlines" updated={newsAt}>
          {news?.length ? (
            <ul className="news">
              {news.slice(0, 7).map((n) => (
                <li key={n.url || n.title}>
                  <a href={n.url} target="_blank" rel="noopener noreferrer">
                    {n.title}
                  </a>
                  <span className="muted small">
                    {n.source} · {time(n.ts)}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">Loading news…</p>
          )}
        </Panel>
      </div>
    </div>
  );
}
