import React, { useEffect, useRef, useState } from "react";
import { usePolling } from "../usePolling.js";
import { api } from "../api.js";
import { useT } from "../i18n/index.jsx";

export default function StocksPage({ authed, showToast }) {
  const t = useT();
  const { data: quotes, lastUpdate, error } = usePolling("/stocks/quotes", 15000);
  const { data: prefs } = usePolling(authed ? "/settings" : null, 30000);
  const [order, setOrder] = useState({ symbol: "", side: "buy", amount: 1 });
  const [msg, setMsg] = useState("");
  const [msgErr, setMsgErr] = useState(false);

  // Prefill share quantity from the preferred stock quantity (once).
  const prefilled = useRef(false);
  useEffect(() => {
    if (!prefilled.current && prefs?.default_amount_stocks) {
      prefilled.current = true;
      setOrder((o) => ({ ...o, amount: prefs.default_amount_stocks }));
    }
  }, [prefs]);

  async function placeOrder(e) {
    e.preventDefault();
    setMsg("");
    setMsgErr(false);
    try {
      const res = await api("/trades", {
        method: "POST",
        body: JSON.stringify({
          symbol: order.symbol,
          side: order.side,
          amount: Number(order.amount),
          order_type: "market",
        }),
      });
      setMsg(t("Order placed: {{side}} {{amount}} {{symbol}} @ {{price}}", { side: res.side, amount: res.amount, symbol: res.symbol, price: res.price }));
      if (showToast) showToast(t("Order placed: {{side}} {{amount}} {{symbol}}", { side: res.side, amount: res.amount, symbol: res.symbol }), "success", t("Order Placed"));
    } catch (err) {
      setMsg(`${t("Error")}: ${err.message}`);
      setMsgErr(true);
      if (showToast) showToast(err.message, "error", t("Order Error"));
    }
  }

  return (
    <div className="grid">
      <section className="card span2">
        <h2>{t("Stock Market (Yahoo Finance)")}</h2>
        <p className="muted small">
          {t("Live stock quotes powered by Yahoo Finance. Last update:")}{" "}
          {lastUpdate ? new Date(lastUpdate).toLocaleTimeString() : "—"}
        </p>
        {error && <div className="error">{error}</div>}
        {quotes?.length ? (
          <table className="table">
            <thead>
              <tr>
                <th>{t("Symbol")}</th>
                <th>{t("Name")}</th>
                <th>{t("Price")}</th>
                <th>{t("Change %")}</th>
                <th>{t("Volume")}</th>
                <th>{t("Action")}</th>
              </tr>
            </thead>
            <tbody>
              {quotes.map((q) => (
                <tr key={q.symbol}>
                  <td><strong>{q.symbol}</strong></td>
                  <td>{q.name}</td>
                  <td>${q.price?.toFixed(2)}</td>
                  <td className={q.change_24h >= 0 ? "up" : "down"}>
                    {q.change_24h >= 0 ? "+" : ""}{q.change_24h?.toFixed(2)}%
                  </td>
                  <td>{q.volume?.toLocaleString()}</td>
                  <td>
                    {authed ? (
                      <button
                        className="linklike"
                        onClick={() => setOrder({ ...order, symbol: q.symbol })}
                      >
                        {t("Trade")}
                      </button>
                    ) : (
                      <span className="muted small">{t("Login to trade")}</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p className="muted">{t("Loading stock quotes…")}</p>
        )}
      </section>

      {authed && (
        <section className="card">
          <h2>{t("Place Stock Order")}</h2>
          <form onSubmit={placeOrder} className="order-form">
            <label>
              {t("Symbol")}
              <input
                value={order.symbol}
                onChange={(e) => setOrder({ ...order, symbol: e.target.value })}
                placeholder="AAPL"
              />
            </label>
            <label>
              {t("Side")}
              <select
                value={order.side}
                onChange={(e) => setOrder({ ...order, side: e.target.value })}
              >
                <option value="buy">{t("Buy")}</option>
                <option value="sell">{t("Sell")}</option>
              </select>
            </label>
            <label>
              {t("Amount")}
              <input
                type="number"
                value={order.amount}
                onChange={(e) => setOrder({ ...order, amount: e.target.value })}
                min="0.01"
                step="0.01"
              />
            </label>
            <button type="submit">{t("Place Order")}</button>
          </form>
          {msg && (
            <div className={msgErr ? "error" : "success"}>
              {msg}
            </div>
          )}
        </section>
      )}

      {!authed && (
        <section className="card">
          <h2>{t("Stock Trading")}</h2>
          <p className="muted">{t("Login to place stock orders.")}</p>
        </section>
      )}
    </div>
  );
}