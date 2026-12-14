import React, { useEffect, useRef, useState } from "react";
import { usePolling } from "../usePolling.js";
import { api } from "../api.js";

export default function StocksPage({ authed, showToast }) {
  const { data: quotes, lastUpdate, error } = usePolling("/stocks/quotes", 15000);
  const { data: prefs } = usePolling(authed ? "/settings" : null, 30000);
  const [order, setOrder] = useState({ symbol: "", side: "buy", amount: 1 });
  const [msg, setMsg] = useState("");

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
      setMsg(`Order placed: ${res.side} ${res.amount} ${res.symbol} @ ${res.price}`);
      if (showToast) showToast(`Order placed: ${res.side} ${res.amount} ${res.symbol}`, "success", "Order Placed");
    } catch (err) {
      setMsg(`Error: ${err.message}`);
      if (showToast) showToast(err.message, "error", "Order Error");
    }
  }

  return (
    <div className="grid">
      <section className="card span2">
        <h2>Stock Market (Yahoo Finance)</h2>
        <p className="muted small">
          Live stock quotes powered by Yahoo Finance. Last update:{" "}
          {lastUpdate ? new Date(lastUpdate).toLocaleTimeString() : "—"}
        </p>
        {error && <div className="error">{error}</div>}
        {quotes?.length ? (
          <table className="table">
            <thead>
              <tr>
                <th>Symbol</th>
                <th>Name</th>
                <th>Price</th>
                <th>Change %</th>
                <th>Volume</th>
                <th>Action</th>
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
                        Trade
                      </button>
                    ) : (
                      <span className="muted small">Login to trade</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p className="muted">Loading stock quotes…</p>
        )}
      </section>

      {authed && (
        <section className="card">
          <h2>Place Stock Order</h2>
          <form onSubmit={placeOrder} className="order-form">
            <label>
              Symbol
              <input
                value={order.symbol}
                onChange={(e) => setOrder({ ...order, symbol: e.target.value })}
                placeholder="AAPL"
              />
            </label>
            <label>
              Side
              <select
                value={order.side}
                onChange={(e) => setOrder({ ...order, side: e.target.value })}
              >
                <option value="buy">Buy</option>
                <option value="sell">Sell</option>
              </select>
            </label>
            <label>
              Amount
              <input
                type="number"
                value={order.amount}
                onChange={(e) => setOrder({ ...order, amount: e.target.value })}
                min="0.01"
                step="0.01"
              />
            </label>
            <button type="submit">Place Order</button>
          </form>
          {msg && (
            <div className={msg.startsWith("Error") ? "error" : "success"}>
              {msg}
            </div>
          )}
        </section>
      )}

      {!authed && (
        <section className="card">
          <h2>Stock Trading</h2>
          <p className="muted">Login to place stock orders.</p>
        </section>
      )}
    </div>
  );
}