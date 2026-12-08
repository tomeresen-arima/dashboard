import React, { useState, useEffect } from "react";
import { usePolling } from "../usePolling.js";
import { api } from "../api.js";

export default function TradesPage() {
  const [limit, setLimit] = useState(20);
  const [offset, setOffset] = useState(0);
  const [symbol, setSymbol] = useState("BTC/USDT");
  const [side, setSide] = useState("buy");
  const [amount, setAmount] = useState("0.001");
  const [msg, setMsg] = useState("");
  const [msgType, setMsgType] = useState("info");

  const [confirmOpen, setConfirmOpen] = useState(false);
  const [pending, setPending] = useState(null);

  const [showProModal, setShowProModal] = useState(false);

  const { data: page, error } = usePolling(
    `/trades?limit=${limit}&offset=${offset}`,
    6000
  );

  const trades = page?.trades ?? [];
  const total = page?.total ?? 0;

  const openConfirm = (type, payload) => {
    setPending({ type, ...payload });
    setConfirmOpen(true);
  };

  const handleConfirm = async () => {
    setConfirmOpen(false);
    const p = pending;
    setPending(null);
    try {
      if (p.type === "place") {
        await api("/trades", {
          method: "POST",
          body: JSON.stringify({
            symbol: p.symbol,
            side: p.side,
            amount: Number(p.amount),
          }),
        });
        setMsg("Order placed.");
        setMsgType("success");
      } else if (p.type === "close") {
        await api(`/trades/${p.id}/close`, { method: "POST" });
        setMsg("Position closed.");
        setMsgType("success");
      }
    } catch (e) {
      setMsg(e.message);
      setMsgType("error");
    }
  };

  const handlePlace = (e) => {
    e.preventDefault();
    setMsg("");
    openConfirm("place", { symbol, side, amount });
  };

  const handleClose = (id) => {
    openConfirm("close", { id });
  };

  const goPrev = () => setOffset((o) => Math.max(0, o - limit));
  const goNext = () =>
    setOffset((o) => (o + limit < total ? o + limit : o));

  if (showProModal) {
    return (
      <div className="modal-overlay" onClick={() => setShowProModal(false)}>
        <div className="modal" onClick={(e) => e.stopPropagation()}>
          <h2>Pro Subscription Required</h2>
          <p>
            Live trading and auto-trade are Pro features ($1/year). Upgrade to
            place real orders and run the bots automatically.
          </p>
          <div className="modal-actions">
            <button onClick={() => setShowProModal(false)}>Not now</button>
            <button
              onClick={() => {
                setShowProModal(false);
                window.location.href = "/subscription";
              }}
            >
              Go to Subscription
            </button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <>
      <div className="grid">
        <section className="card">
          <h2>Manual Order</h2>
          <form onSubmit={handlePlace} className="order-form">
            <label>
              Symbol
              <input
                value={symbol}
                onChange={(e) => setSymbol(e.target.value.toUpperCase())}
              />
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
            <button type="submit">Place Order</button>
          </form>
          {msg && (
            <p className={msgType === "success" ? "success" : "error"}>
              {msg}
            </p>
          )}
        </section>

        <section className="card span2">
          <h2>
            Trades
            <span
              className="muted"
              style={{ fontSize: "0.8em", fontWeight: "500" }}
            >
              {" "}({total} total)
            </span>
          </h2>
          {error && <p className="error">{error}</p>}
          {error && error.includes("402") && (
            <button onClick={() => setShowProModal(true)}>Upgrade to Pro</button>
          )}
          {trades.length ? (
            <>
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
                  {trades.map((t) => (
                    <tr key={t.id}>
                      <td>{t.id}</td>
                      <td>{t.bot}</td>
                      <td>{t.symbol.replace("/USDT", "")}</td>
                      <td className={t.side === "buy" ? "up" : "down"}>
                        {t.side}
                      </td>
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
                          <button
                            className="linklike"
                            onClick={() => handleClose(t.id)}
                          >
                            Close
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <div className="pagination">
                <button
                  disabled={offset === 0}
                  onClick={goPrev}
                  className="linklike"
                >
                  Prev
                </button>
                <span className="muted small">
                  {offset + 1}-{Math.min(offset + limit, total)} of {total}
                </span>
                <button
                  disabled={offset + limit >= total}
                  onClick={goNext}
                  className="linklike"
                >
                  Next
                </button>
              </div>
            </>
          ) : (
            <div className="empty-state">
              <p>No trades yet.</p>
              <p className="muted small">
                Place your first order above, or enable auto-trade in Settings to
                let the bots trade for you.
              </p>
            </div>
          )}
        </section>
      </div>

      {confirmOpen && pending && (
        <div className="modal-overlay" onClick={() => setConfirmOpen(false)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <h3>Confirm Order</h3>
            <p>
              {pending.type === "place"
                ? `Place ${pending.side.toUpperCase()} ${pending.amount} ${
                    pending.symbol
                  }?`
                : `Close position #${pending.id}?`}
            </p>
            <div className="modal-actions">
              <button onClick={() => setConfirmOpen(false)}>Cancel</button>
              <button onClick={handleConfirm} className="confirm">
                Confirm
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}