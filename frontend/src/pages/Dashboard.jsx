import React, { useEffect, useState } from "react";
import { usePolling } from "../usePolling.js";
import { api } from "../api.js";

function formatLastUpdate(ts) {
  if (!ts) return "";
  const seconds = Math.floor((Date.now() - ts) / 1000);
  if (seconds < 60) return `${seconds}s ago`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ago`;
  return `${Math.floor(seconds / 3600)}h ago`;
}

function Globe() {
  const points = [];
  const count = 160;
  const radius = 90;
  for (let i = 0; i < count; i++) {
    const phi = Math.acos(-1 + (2 * i) / count);
    const theta = Math.sqrt(count * Math.PI) * phi;
    const x = radius * Math.sin(phi) * Math.cos(theta);
    const y = radius * Math.sin(phi) * Math.sin(theta);
    const z = radius * Math.cos(phi);
    points.push({ x, y, z, i });
  }
  return (
    <div className="globe-wrap">
      <div className="globe">
        {points.map((p) => (
          <div
            key={p.i}
            className="globe-dot"
            style={{
              transform: `translate3d(${p.x}px, ${p.y}px, ${p.z}px)`,
              background:
                p.i % 3 === 0
                  ? "rgba(79, 140, 255, 0.9)"
                  : p.i % 3 === 1
                  ? "rgba(22, 199, 132, 0.8)"
                  : "rgba(234, 57, 67, 0.7)",
            }}
          />
        ))}
        <div className="globe-glow" />
      </div>
      <div className="globe-label">Arima Global Markets</div>
    </div>
  );
}

function Sparkline({ points }) {
  if (!points || points.length < 2) return null;
  const w = 120,
    h = 32;
  const min = Math.min(...points);
  const max = Math.max(...points);
  const range = max - min || 1;
  const d = points
    .map((p, i) => {
      const x = (i / (points.length - 1)) * w;
      const y = h - ((p - min) / range) * h;
      return `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
  const up = points[points.length - 1] >= points[0];
  return (
    <svg width={w} height={h} className="spark">
      <path d={d} fill="none" stroke={up ? "#16c784" : "#ea3943"} strokeWidth="2" />
    </svg>
  );
}

export default function Dashboard() {
  const { data: prices, lastUpdate: pricesLastUpdate } = usePolling("/market/prices", 6000);
  const { data: sentiment, lastUpdate: sentimentLastUpdate } = usePolling("/market/sentiment", 8000);
  const { data: signals, lastUpdate: signalsLastUpdate } = usePolling("/bots/signals", 7000);
  const { data: profit, lastUpdate: profitLastUpdate } = usePolling("/bots/profitability", 10000);
  const { data: news, lastUpdate: newsLastUpdate } = usePolling("/market/news", 60000);
  const [botStatus, setBotStatus] = useState(null);

  async function loadBotStatus() {
    try {
      const status = await api("/bots/status");
      setBotStatus(status);
    } catch (e) {
      console.error("Failed to load bot status:", e);
    }
  }

  useEffect(() => {
    loadBotStatus();
  }, []);

  async function toggleBot() {
    try {
      const newStatus = !botStatus?.enabled;
      await api("/bots/toggle", {
        method: "POST",
        body: JSON.stringify({ enabled: newStatus }),
      });
      setBotStatus({ ...botStatus, enabled: newStatus });
    } catch (e) {
      console.error("Failed to toggle bot:", e);
    }
  }

  return (
    <div className="grid">
      <section className="card span2 globe-hero">
        <Globe />
      </section>
      <section className="card">
        <h2>Bot Status</h2>
        {botStatus ? (
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginBottom: '10px' }}>
              <span className={`badge ${botStatus.enabled ? 'bullish' : 'bearish'}`}>
                {botStatus.enabled ? 'Running' : 'Stopped'}
              </span>
              <button
                onClick={toggleBot}
                style={{ padding: '6px 12px', fontSize: '13px' }}
              >
                {botStatus.enabled ? 'Stop Bot' : 'Start Bot'}
              </button>
            </div>
            <p className="muted small">
              Manager: {botStatus.manager?.running ? 'Active' : 'Inactive'} | 
              Total signals: {botStatus.manager?.total_signals || 0}
            </p>
          </div>
        ) : (
          <p className="muted">Loading bot status…</p>
        )}
      </section>

      <section className="card span2">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <h2>Live Prices</h2>
          <span className="muted small">{formatLastUpdate(pricesLastUpdate)}</span>
        </div>
        {prices?.length ? (
          <table className="table">
            <thead>
              <tr>
                <th>Coin</th>
                <th>Price</th>
                <th>24h %</th>
                <th>Trend</th>
              </tr>
            </thead>
            <tbody>
              {prices.map((p) => (
                <tr key={p.symbol}>
                  <td>{p.symbol.replace("/USDT", "")}</td>
                  <td>${p.price.toLocaleString()}</td>
                  <td className={p.change_24h >= 0 ? "up" : "down"}>
                    {p.change_24h >= 0 ? "+" : ""}
                    {p.change_24h.toFixed(2)}%
                  </td>
                  <td>
                    <span className={p.change_24h >= 0 ? "up" : "down"}>
                      {p.change_24h >= 0 ? "▲" : "▼"}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p className="muted">Loading prices…</p>
        )}
      </section>

      <section className="card">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <h2>Sentiment</h2>
          <span className="muted small">{formatLastUpdate(sentimentLastUpdate)}</span>
        </div>
        {sentiment?.length ? (
          <ul className="list">
            {sentiment.map((s) => (
              <li key={s.symbol}>
                <span>{s.symbol.replace("/USDT", "")}</span>
                <span className={`badge ${s.label}`}>{s.label}</span>
                <span className="muted">{s.score.toFixed(2)}</span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="muted">Loading sentiment…</p>
        )}
      </section>

      <section className="card">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <h2>Live Signals</h2>
          <span className="muted small">{formatLastUpdate(signalsLastUpdate)}</span>
        </div>
        {signals?.length ? (
          <ul className="list signals">
            {signals.slice(0, 8).map((s, i) => (
              <li key={i}>
                <span className={`pill ${s.side}`}>{s.side.toUpperCase()}</span>
                <span>{s.symbol.replace("/USDT", "")}</span>
                <span className="muted">{s.bot}</span>
                <span className="muted">{(s.strength * 100).toFixed(0)}%</span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="muted">Waiting for signals…</p>
        )}
      </section>

      <section className="card">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <h2>Bot Profitability (preview)</h2>
          <span className="muted small">{formatLastUpdate(profitLastUpdate)}</span>
        </div>
        {profit && Object.keys(profit.by_bot || {}).length ? (
          <table className="table">
            <thead>
              <tr>
                <th>Bot</th>
                <th>Trades</th>
                <th>Win %</th>
                <th>PnL</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(profit.by_bot).map(([bot, v]) => (
                <tr key={bot}>
                  <td>{bot}</td>
                  <td>{v.trades}</td>
                  <td>{(v.win_rate * 100).toFixed(0)}%</td>
                  <td className={v.pnl >= 0 ? "up" : "down"}>
                    {v.pnl.toFixed(2)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p className="muted">No trades yet. Enable auto-trade in Settings.</p>
        )}
      </section>

      <section className="card span2">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <h2>News Headlines</h2>
          <span className="muted small">{formatLastUpdate(newsLastUpdate)}</span>
        </div>
        {news?.length ? (
          <ul className="news">
            {news.slice(0, 10).map((n, i) => (
              <li key={i}>
                <a href={n.url} target="_blank" rel="noreferrer">
                  {n.title}
                </a>
                <span className="muted"> — {n.source}</span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="muted">Loading news…</p>
        )}
      </section>
    </div>
  );
}