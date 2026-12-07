import React, { useState } from "react";
import { usePolling } from "../usePolling.js";
import { api } from "../api.js";

export default function TradesPage() {
  const { data: trades, error } = usePolling("/trades", 6000);
  const [symbol, setSymbol] = useState("BTC/USDT");
  const [side, setSide] = useState("buy");
  const [amount, setAmount] = useState("0.001");
  const [msg, setMsg] = useState("");
  const [filterStatus, setFilterStatus] = useState("all");
  const [filterBot, setFilterBot] = useState("all");

  async function place() {
    setMsg("");
    try {
      await api("/trades", {
        method: "POST",
        body: JSON.stringify({ symbol, side, amount: Number(amount) }),
      });
      setMsg("Order placed.");
    } catch (e) {
      setMsg(e.message);
    }
  }

  async function close(id) {
    try {
      await api(`/trades/${id}/close`, { method: "POST" });
    } catch (e) {
      setMsg(e.message);
    }
  }

  const filteredTrades = trades?.filter((t) => {
    if (filterStatus !== "all" && t.status !== filterStatus) return false;
    if (filterBot !== "all" && t.bot !== filterBot) return false;
    return true;
  }) || [];

  const uniqueBots = [...new Set(trades?.map((t) => t.bot) || [])];

  return (
    <div className="grid">
      <section className="card">
        <h2>Manual Order</h2>
        <label>
          Symbol
          <input value={symbol} onChange={(e) => setSymbol(e.target.value)} />
        </label>
        <label>
          Side
          <select value={side} onChange={(e) => setSide(e.target.value)}>
            <option value="buy">Buy / Long</option>
            <option value="sell">Sell / Short</option>
          </select>
        </label>
        <label>
          Amount
          <input value={amount} onChange={(e) => setAmount(e.target.value)} />
        </label>
        <button onClick={place}>Place</button>
        {msg && <p className="muted small">{msg}</p>}
      </section>

      <section className="card span2">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '12px' }}>
          <h2>Trades</h2>
          <div style={{ display: 'flex', gap: '10px' }}>
            <select
              value={filterStatus}
              onChange={(e) => setFilterStatus(e.target.value)}
              style={{ padding: '6px', borderRadius: '6px', background: 'var(--panel2)', border: '1px solid var(--border)', color: 'var(--text)' }}
            >
              <option value="all">All Status</option>
              <option value="open">Open</option>
              <option value="closed">Closed</option>
            </select>
            <select
              value={filterBot}
              onChange={(e) => setFilterBot(e.target.value)}
              style={{ padding: '6px', borderRadius: '6px', background: 'var(--panel2)', border: '1px solid var(--border)', color: 'var(--text)' }}
            >
              <option value="all">All Bots</option>
              {uniqueBots.map((bot) => (
                <option key={bot} value={bot}>{bot}</option>
              ))}
            </select>
          </div>
        </div>
        {error && <p className="error">{error}</p>}
        {filteredTrades?.length ? (
          <table className="table">
            <thead>
              <tr>
                <th>ID</th>
                <th>Bot</th>
                <th>Coin</th>
                <th>Side</th>
                <th>Amt</th>
                <th>Price</th>
                <th>Lev</th>
                <th>Mode</th>
                <th>Status</th>
                <th>PnL</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {filteredTrades.map((t) => (
                <tr key={t.id}>
                  <td>{t.id}</td>
                  <td>{t.bot}</td>
                  <td>{t.symbol.replace("/USDT", "")}</td>
                  <td className={t.side === "buy" ? "up" : "down"}>{t.side}</td>
                  <td>{t.amount}</td>
                  <td>{t.price}</td>
                  <td>{t.leverage}x</td>
                  <td>{t.mode}</td>
                  <td>{t.status}</td>
                  <td className={t.pnl >= 0 ? "up" : "down"}>
                    {t.pnl.toFixed(2)}
                  </td>
                  <td>
                    {t.status === "open" && (
                      <button className="linklike" onClick={() => close(t.id)}>
                        Close
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p className="muted">No trades yet.</p>
        )}
      </section>
    </div>
  );
}