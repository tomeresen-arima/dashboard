import React, { useState } from "react";
import { usePolling } from "../usePolling.js";
import { api } from "../api.js";

export default function ScreenersPage({ authed, showToast }) {
  const [activeTab, setActiveTab] = useState("crypto");
  const { data: cryptoData, lastUpdate: cryptoUpdate, error: cryptoError } = usePolling("/screeners/crypto", 30000);
  const { data: stockData, lastUpdate: stockUpdate, error: stockError } = usePolling("/screeners/stocks", 60000);

  const cryptoResults = cryptoData?.results || [];
  const stockResults = stockData?.results || [];

  async function handleTrade(symbol) {
    if (!authed) {
      showToast("Please log in to trade", "error");
      return;
    }
    try {
      const res = await api("/trades", {
        method: "POST",
        body: JSON.stringify({ symbol, side: "buy", amount: 100, order_type: "market" }),
      });
      showToast(`Trade placed: Buy ${symbol} @ $${res.price?.toFixed(2)}`, "success");
    } catch (e) {
      showToast(`Trade failed: ${e.message}`, "error");
    }
  }

  return (
    <div className="grid">
      <section className="card span2">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16 }}>
          <h2>Market Screeners</h2>
          <div style={{ display: "flex", gap: 8 }}>
            <button
              className={activeTab === "crypto" ? "btn-primary" : ""}
              onClick={() => setActiveTab("crypto")}
            >
              Crypto Screener
            </button>
            <button
              className={activeTab === "stocks" ? "btn-primary" : ""}
              onClick={() => setActiveTab("stocks")}
            >
              Stock Screener
            </button>
          </div>
        </div>

        <p className="muted small">
          {activeTab === "crypto"
            ? "Hunting breakouts & EMA crossovers. Updated: " + (cryptoUpdate ? new Date(cryptoUpdate).toLocaleTimeString() : "—")
            : "5-year profitability & expected price. Updated: " + (stockUpdate ? new Date(stockUpdate).toLocaleTimeString() : "—")}
        </p>

        {activeTab === "crypto" && (
          <>
            {cryptoError && <div className="error">{cryptoError}</div>}
            {cryptoResults.length ? (
              <table className="table">
                <thead>
                  <tr>
                    <th>Symbol</th>
                    <th>Price</th>
                    <th>24h %</th>
                    <th>RSI</th>
                    <th>EMA Cross</th>
                    <th>Signals</th>
                    <th>Breakout</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {cryptoResults.map((r) => (
                    <tr key={r.symbol}>
                      <td><strong>{r.symbol.replace("/USDT", "")}</strong></td>
                      <td>${r.price?.toLocaleString()}</td>
                      <td className={r.change_24h >= 0 ? "up" : "down"}>
                        {r.change_24h >= 0 ? "+" : ""}{r.change_24h?.toFixed(2)}%
                      </td>
                      <td className={r.rsi > 70 ? "down" : r.rsi < 30 ? "up" : ""}>{r.rsi}</td>
                      <td>
                        <span className={`badge ${r.ema_cross === "bullish" ? "bullish" : r.ema_cross === "bearish" ? "bearish" : "neutral"}`}>
                          {r.ema_cross}
                        </span>
                      </td>
                      <td>
                        {r.signals.map((s) => (
                          <span key={s} className="pill buy" style={{ marginRight: 4 }}>{s}</span>
                        ))}
                      </td>
                      <td>{r.breakout ? `🔥 ${(r.breakout_strength * 100).toFixed(0)}%` : "—"}</td>
                      <td>
                        <button className="linklike" onClick={() => handleTrade(r.symbol)}>
                          Trade
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p className="muted">No signals detected. Waiting for breakouts…</p>
            )}
          </>
        )}

        {activeTab === "stocks" && (
          <>
            {stockError && <div className="error">{stockError}</div>}
            {stockResults.length ? (
              <table className="table">
                <thead>
                  <tr>
                    <th>Symbol</th>
                    <th>Name</th>
                    <th>Price</th>
                    <th>Expected</th>
                    <th>Upside %</th>
                    <th>5Y Return</th>
                    <th>Score</th>
                    <th>Rating</th>
                  </tr>
                </thead>
                <tbody>
                  {stockResults.map((r) => (
                    <tr key={r.symbol}>
                      <td><strong>{r.symbol}</strong></td>
                      <td>{r.name}</td>
                      <td>${r.current_price?.toFixed(2)}</td>
                      <td>${r.expected_price?.toFixed(2)}</td>
                      <td className={r.upside_pct >= 0 ? "up" : "down"}>
                        {r.upside_pct >= 0 ? "+" : ""}{r.upside_pct?.toFixed(2)}%
                      </td>
                      <td className={r.metrics?.total_return_5y >= 0 ? "up" : "down"}>
                        {r.metrics?.total_return_5y >= 0 ? "+" : ""}{r.metrics?.total_return_5y?.toFixed(0)}%
                      </td>
                      <td>
                        <div style={{ width: 60, height: 6, background: "var(--border)", borderRadius: 3 }}>
                          <div style={{
                            width: `${r.profitability_score}%`,
                            height: "100%",
                            background: r.profitability_score >= 75 ? "var(--up)" : r.profitability_score >= 50 ? "#f59e0b" : "var(--down)",
                            borderRadius: 3,
                          }} />
                        </div>
                        <span className="small muted">{r.profitability_score}</span>
                      </td>
                      <td>
                        <span className={`badge ${r.rating === "Excellent" ? "bullish" : r.rating === "Good" ? "bullish" : "neutral"}`}>
                          {r.rating}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p className="muted">Loading stock analysis…</p>
            )}
          </>
        )}
      </section>
    </div>
  );
}