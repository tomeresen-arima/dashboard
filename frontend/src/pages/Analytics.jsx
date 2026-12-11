import React from "react";
import { usePolling } from "../usePolling.js";

export default function AnalyticsPage({ authed }) {
  const { data: analytics, lastUpdate: analyticsUpdate } = usePolling(authed ? "/bots/analytics" : null, 30000);
  const { data: riskData, lastUpdate: riskUpdate } = usePolling(authed ? "/bots/risk-status" : null, 15000);
  const { data: autolearnData } = usePolling(authed ? "/bots/autolearn-status" : null, 60000);
  const { data: mtfData } = usePolling("/bots/mtf-signals", 30000);
  const { data: portfolioData } = usePolling(authed ? "/bots/portfolio" : null, 30000);

  if (!authed) {
    return (
      <div className="grid">
        <section className="card span2">
          <h2>Portfolio Analytics</h2>
          <p className="muted">Log in to view your portfolio analytics, risk status, and autolearning performance.</p>
        </section>
      </div>
    );
  }

  const formatPct = (v) => v != null ? `${v >= 0 ? "+" : ""}${v.toFixed(2)}%` : "—";

  return (
    <div className="grid">
      {/* Risk Status */}
      <section className="card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <h2>Risk Status</h2>
          <span className="muted small">{riskUpdate ? new Date(riskUpdate).toLocaleTimeString() : ""}</span>
        </div>
        {riskData ? (
          <div>
            <div style={{ display: "flex", gap: 16, marginBottom: 12 }}>
              <div>
                <div className="muted small">Trading Allowed</div>
                <div className={riskData.trading_allowed ? "up" : "down"} style={{ fontSize: 20, fontWeight: 700 }}>
                  {riskData.trading_allowed ? "✓ Yes" : "✗ Blocked"}
                </div>
              </div>
              <div>
                <div className="muted small">Today PnL</div>
                <div className={riskData.today_pnl >= 0 ? "up" : "down"} style={{ fontSize: 20, fontWeight: 700 }}>
                  ${riskData.today_pnl?.toFixed(2)}
                </div>
              </div>
            </div>
            <p className="small muted">
              Daily loss: {riskData.today_loss_pct?.toFixed(2)}% (limit: -{riskData.daily_loss_limit_pct}%)
            </p>
            <p className="small muted">
              Max drawdown: {riskData.max_drawdown_pct?.toFixed(2)}%
            </p>
          </div>
        ) : (
          <p className="muted">Loading risk status…</p>
        )}
      </section>

      {/* Portfolio Summary */}
      <section className="card">
        <h2>Portfolio Summary</h2>
        {portfolioData ? (
          <div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
              <div>
                <div className="muted small">Total PnL</div>
                <div className={portfolioData.total_pnl >= 0 ? "up" : "down"} style={{ fontSize: 22, fontWeight: 700 }}>
                  ${portfolioData.total_pnl?.toFixed(2)}
                </div>
              </div>
              <div>
                <div className="muted small">Win Rate</div>
                <div style={{ fontSize: 22, fontWeight: 700 }}>
                  {portfolioData.win_rate ? `${(portfolioData.win_rate * 100).toFixed(0)}%` : "—"}
                </div>
              </div>
              <div>
                <div className="muted small">Profit Factor</div>
                <div style={{ fontSize: 22, fontWeight: 700 }}>
                  {portfolioData.profit_factor?.toFixed(2) || "—"}
                </div>
              </div>
              <div>
                <div className="muted small">Open Positions</div>
                <div style={{ fontSize: 22, fontWeight: 700 }}>
                  {portfolioData.open_positions}
                </div>
              </div>
            </div>
          </div>
        ) : (
          <p className="muted">Loading portfolio…</p>
        )}
      </section>

      {/* Advanced Analytics */}
      <section className="card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <h2>Advanced Metrics</h2>
          <span className="muted small">{analyticsUpdate ? new Date(analyticsUpdate).toLocaleTimeString() : ""}</span>
        </div>
        {analytics ? (
          <div>
            <table className="table">
              <tbody>
                <tr>
                  <td className="muted">Sharpe Ratio</td>
                  <td className={analytics.sharpe_ratio > 1 ? "up" : analytics.sharpe_ratio > 0 ? "" : "down"}>
                    {analytics.sharpe_ratio?.toFixed(3)}
                  </td>
                </tr>
                <tr>
                  <td className="muted">Sortino Ratio</td>
                  <td>{analytics.sortino_ratio?.toFixed(3)}</td>
                </tr>
                <tr>
                  <td className="muted">Calmar Ratio</td>
                  <td>{analytics.calmar_ratio?.toFixed(3)}</td>
                </tr>
                <tr>
                  <td className="muted">Total Return</td>
                  <td className={analytics.total_return_pct >= 0 ? "up" : "down"}>
                    {formatPct(analytics.total_return_pct)}
                  </td>
                </tr>
                <tr>
                  <td className="muted">Final Equity</td>
                  <td>${analytics.final_equity?.toFixed(2)}</td>
                </tr>
                <tr>
                  <td className="muted">Alpha (annual %)</td>
                  <td>{analytics.alpha_beta?.alpha?.toFixed(2)}%</td>
                </tr>
                <tr>
                  <td className="muted">Beta</td>
                  <td>{analytics.alpha_beta?.beta?.toFixed(3)}</td>
                </tr>
              </tbody>
            </table>
          </div>
        ) : (
          <p className="muted">Loading analytics…</p>
        )}
      </section>

      {/* Autolearning */}
      <section className="card">
        <h2>Autolearning Status</h2>
        {autolearnData?.performance ? (
          <div>
            <p className="small muted" style={{ marginBottom: 10 }}>
              Best bot: <strong>{autolearnData.best_bot || "—"}</strong>
            </p>
            {Object.entries(autolearnData.performance).map(([botId, p]) => (
              <div key={botId} style={{ marginBottom: 10, paddingBottom: 10, borderBottom: "1px solid var(--border)" }}>
                <div style={{ display: "flex", justifyContent: "space-between" }}>
                  <strong>{botId}</strong>
                  <span className={p.win_rate >= 50 ? "up" : "down"}>{p.win_rate}% win</span>
                </div>
                <div className="small muted">
                  Trades: {p.total_trades} · PnL: ${p.total_pnl?.toFixed(2)} · PF: {p.profit_factor}
                </div>
                {autolearnData.adjustments?.[botId] && (
                  <div className="small" style={{ color: "#f59e0b", marginTop: 4 }}>
                    ⚠ {autolearnData.adjustments[botId].reason}
                  </div>
                )}
              </div>
            ))}
          </div>
        ) : (
          <p className="muted">No autolearning data yet. Trade to start learning.</p>
        )}
      </section>

      {/* Multi-Timeframe Signals */}
      <section className="card span2">
        <h2>Multi-Timeframe Signals</h2>
        <p className="muted small">Aggregated signals from 1m/5m/15m/1h/4h/1d timeframes</p>
        {mtfData?.results?.length ? (
          <table className="table">
            <thead>
              <tr>
                <th>Symbol</th>
                <th>Signal</th>
                <th>Score</th>
                <th>Confluence</th>
                <th>1m</th>
                <th>5m</th>
                <th>15m</th>
                <th>1h</th>
                <th>4h</th>
                <th>1d</th>
              </tr>
            </thead>
            <tbody>
              {mtfData.results.slice(0, 8).map((r) => (
                <tr key={r.symbol}>
                  <td><strong>{r.symbol.replace("/USDT", "")}</strong></td>
                  <td>
                    <span className={`pill ${r.signal.includes("BUY") ? "buy" : r.signal.includes("SELL") ? "sell" : ""}`}>
                      {r.signal}
                    </span>
                  </td>
                  <td className={r.score > 0 ? "up" : r.score < 0 ? "down" : ""}>
                    {r.score?.toFixed(2)}
                  </td>
                  <td>
                    <span className="up">{r.confluence.bullish}↑</span>
                    {" / "}
                    <span className="down">{r.confluence.bearish}↓</span>
                    <span className="muted"> / {r.confluence.total}</span>
                  </td>
                  {["1m", "5m", "15m", "1h", "4h", "1d"].map((tf) => (
                    <td key={tf}>
                      {r.timeframes[tf] ? (
                        <span className={r.timeframes[tf].score > 0.1 ? "up" : r.timeframes[tf].score < -0.1 ? "down" : "muted"}>
                          {r.timeframes[tf].score > 0 ? "▲" : r.timeframes[tf].score < 0 ? "▼" : "●"}
                          {Math.abs(r.timeframes[tf].score).toFixed(1)}
                        </span>
                      ) : "—"}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p className="muted">Loading MTF signals…</p>
        )}
      </section>
    </div>
  );
}