import React, { useState } from "react";
import { usePolling } from "../usePolling.js";
import { api } from "../api.js";
import { useT } from "../i18n/index.jsx";

export default function ScreenersPage({ authed, showToast }) {
  const t = useT();
  const [activeTab, setActiveTab] = useState("crypto");
  const { data: cryptoData, lastUpdate: cryptoUpdate, error: cryptoError } = usePolling("/screeners/crypto", 30000);
  const { data: stockData, lastUpdate: stockUpdate, error: stockError } = usePolling("/screeners/stocks", 60000);
  const { data: prefs } = usePolling(authed ? "/settings" : null, 30000);

  const cryptoResults = cryptoData?.results || [];
  const stockResults = stockData?.results || [];

  async function handleTrade(symbol, assetClass, side = "buy") {
    if (!authed) {
      showToast(t("Please log in to trade"), "error");
      return;
    }
    const amount = assetClass === "stocks"
      ? Number(prefs?.default_amount_stocks) || 1
      : Number(prefs?.default_amount_crypto) || 0.01;
    try {
      const res = await api("/trades", {
        method: "POST",
        body: JSON.stringify({ symbol, side, amount, order_type: "market", asset_class: assetClass }),
      });
      showToast(t("Trade placed: {{side}} {{symbol}} @ ${price}", { side: side === "buy" ? t("Buy") : t("Sell"), symbol, price: res.price?.toFixed(2) }), "success");
    } catch (e) {
      showToast(t("Trade failed: {{message}}", { message: e.message }), "error");
    }
  }

  return (
    <div className="grid">
      <section className="card span2">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16 }}>
          <h2>{t("Market Screeners")}</h2>
          <div style={{ display: "flex", gap: 8 }}>
            <button
              className={activeTab === "crypto" ? "btn-primary" : ""}
              onClick={() => setActiveTab("crypto")}
            >
              {t("Crypto Screener")}
            </button>
            <button
              className={activeTab === "stocks" ? "btn-primary" : ""}
              onClick={() => setActiveTab("stocks")}
            >
              {t("Stock Screener")}
            </button>
          </div>
        </div>

        <p className="muted small">
          {activeTab === "crypto"
            ? `${t("Hunting breakouts & EMA crossovers. Updated:")} ` + (cryptoUpdate ? new Date(cryptoUpdate).toLocaleTimeString() : "—")
            : `${t("Combined profitability + technical + fundamental score. Updated:")} ` + (stockUpdate ? new Date(stockUpdate).toLocaleTimeString() : "—")}
        </p>

        {activeTab === "crypto" && (
          <>
            {cryptoError && <div className="error">{cryptoError}</div>}
            {cryptoResults.length ? (
              <table className="table">
                <thead>
                  <tr>
                    <th>{t("Symbol")}</th>
                    <th>{t("Price")}</th>
                    <th>{t("24h %")}</th>
                    <th>RSI</th>
                    <th>{t("EMA Cross")}</th>
                    <th>{t("Signals")}</th>
                    <th>{t("Breakout")}</th>
                    <th>{t("Action")}</th>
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
                          {t(r.ema_cross)}
                        </span>
                      </td>
                      <td>
                        {r.signals.map((s) => (
                          <span key={s} className="pill buy" style={{ marginRight: 4 }}>{s}</span>
                        ))}
                      </td>
                      <td>{r.breakout ? `🔥 ${(r.breakout_strength * 100).toFixed(0)}%` : "—"}</td>
                      <td>
                        <button className="linklike" onClick={() => handleTrade(r.symbol, "crypto")}>
                          {t("Trade")}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p className="muted">{t("No signals detected. Waiting for breakouts…")}</p>
            )}
          </>
        )}

        {activeTab === "stocks" && (
          <>
            {stockError && <div className="error">{stockError}</div>}
            {stockResults.length ? (
              <div className="scroll">
              <table className="table">
                <thead>
                  <tr>
                    <th>{t("Symbol")}</th>
                    <th>{t("Name")}</th>
                    <th>{t("Price")}</th>
                    <th>{t("Expected")}</th>
                    <th>{t("Upside %")}</th>
                    <th>{t("1M %")}</th>
                    <th>RSI</th>
                    <th>{t("52W High %")}</th>
                    <th>{t("Signals")}</th>
                    <th>{t("Combined")}</th>
                    <th>{t("Signal")}</th>
                    <th>{t("Rating")}</th>
                    <th>{t("Action")}</th>
                  </tr>
                </thead>
                <tbody>
                  {stockResults.map((r) => {
                    const combined = r.combined_score ?? r.profitability_score ?? 0;
                    const sig = r.signal || (r.recommendation === "Strong Buy" || r.recommendation === "Buy" ? "BUY" : r.recommendation === "Hold" ? "HOLD" : r.recommendation ? "SELL" : null);
                    return (
                    <tr key={r.symbol}>
                      <td><strong>{r.symbol}</strong></td>
                      <td>{r.name}</td>
                      <td>${r.current_price?.toFixed(2)}</td>
                      <td>${r.expected_price?.toFixed(2)}</td>
                      <td className={r.upside_pct >= 0 ? "up" : "down"}>
                        {r.upside_pct >= 0 ? "+" : ""}{r.upside_pct?.toFixed(2)}%
                      </td>
                      <td className={r.technical?.return_1m >= 0 ? "up" : "down"}>
                        {r.technical?.return_1m != null ? `${r.technical.return_1m >= 0 ? "+" : ""}${r.technical.return_1m.toFixed(1)}%` : "—"}
                      </td>
                      <td className={r.technical?.rsi_14 > 70 ? "down" : r.technical?.rsi_14 < 30 ? "up" : ""}>
                        {r.technical?.rsi_14 ?? "—"}
                      </td>
                      <td className={r.technical?.dist_to_52w_high_pct >= -2 ? "up" : ""}>
                        {r.technical?.dist_to_52w_high_pct != null ? `${r.technical.dist_to_52w_high_pct.toFixed(1)}%` : "—"}
                      </td>
                      <td>
                        {(r.signals || []).map((s) => (
                          <span key={s} className="pill buy" style={{ marginRight: 4 }}>{s}</span>
                        ))}
                      </td>
                      <td>
                        <div style={{ width: 60, height: 6, background: "var(--border)", borderRadius: 3 }}>
                          <div style={{
                            width: `${Math.min(100, Math.max(0, combined))}%`,
                            height: "100%",
                            background: combined >= 75 ? "var(--up)" : combined >= 50 ? "#f59e0b" : "var(--down)",
                            borderRadius: 3,
                          }} />
                        </div>
                        <span className="small muted">{combined}</span>
                      </td>
                      <td>
                        {sig ? (
                          <span className={`pill ${sig === "BUY" ? "buy" : sig === "SELL" ? "sell" : ""}`}
                            style={sig === "HOLD" ? { background: "var(--panel2)", color: "var(--muted)" } : undefined}>
                            {t(sig)}
                          </span>
                        ) : <span className="muted">—</span>}
                      </td>
                      <td>
                        <span className={`badge ${r.recommendation === "Strong Buy" || r.recommendation === "Buy" ? "bullish" : r.recommendation === "Sell" || r.recommendation === "Reduce" ? "bearish" : "neutral"}`}>
                          {t(r.recommendation || r.rating || "")}
                        </span>
                        <div className="small muted">
                          P {r.profitability_score} · T {r.technical_score}
                          {r.fundamental_score != null ? ` · F ${r.fundamental_score}` : ""}
                        </div>
                      </td>
                      <td>
                        <button className="linklike up" onClick={() => handleTrade(r.symbol, "stocks", "buy")}>{t("Buy")}</button>{" "}
                        <button className="linklike down" onClick={() => handleTrade(r.symbol, "stocks", "sell")}>{t("Sell")}</button>
                        <div className="small muted">{t("paper · qty {{qty}}", { qty: Number(prefs?.default_amount_stocks) || 1 })}</div>
                      </td>
                    </tr>
                    );
                  })}
                </tbody>
              </table>
              </div>
            ) : (
              <p className="muted">{t("Loading stock analysis…")}</p>
            )}
          </>
        )}
      </section>
    </div>
  );
}