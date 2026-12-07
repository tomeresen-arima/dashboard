import React, { useState } from "react";
import { api } from "../api.js";
import { usePolling } from "../usePolling.js";

const FREE = ["ArimaSNA22 bot", "Live prices, sentiment and news", "Paper trading"];
const PRO = [
  "Both bots, including CryptoLive7AI",
  "Live trading on your exchange",
  "Auto-trading with leverage and position limits",
  "Everything in Free",
];

export default function SubscriptionPage({ onChange }) {
  const { data: sub, refresh } = usePolling("/subscription", 30000);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  async function subscribe() {
    setBusy(true);
    setMsg("");
    setErr("");
    try {
      const r = await api("/subscription/subscribe", {
        method: "POST",
        body: JSON.stringify({}),
      });
      setMsg(r.message);
      refresh();
      onChange?.();
    } catch (e) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="dash">
      <div className="page-head">
        <div>
          <h1>Plan</h1>
          <p className="muted">
            {sub?.is_pro
              ? `Pro is active${sub.pro_expires_at ? ` until ${sub.pro_expires_at.slice(0, 10)}` : ""}.`
              : "You're on the Free plan."}
          </p>
        </div>
      </div>

      <div className="plans">
        <section className={`card plan ${sub && !sub.is_pro ? "current" : ""}`}>
          <h2>Free</h2>
          <p className="price">
            $0
          </p>
          <ul className="features">
            {FREE.map((f) => (
              <li key={f}>{f}</li>
            ))}
          </ul>
        </section>

        <section className={`card plan featured ${sub?.is_pro ? "current" : ""}`}>
          <h2>Pro</h2>
          <p className="price">
            ${sub?.price_usd ?? 1}
            <span>/{sub?.period ?? "year"}</span>
          </p>
          <ul className="features">
            {PRO.map((f) => (
              <li key={f}>{f}</li>
            ))}
          </ul>
          <button
            className="btn block"
            disabled={busy || !sub || sub.is_pro || !sub.mock_checkout}
            onClick={subscribe}
          >
            {sub?.is_pro ? "Current plan" : busy ? "Processing…" : "Upgrade to Pro"}
          </button>
          {sub && !sub.is_pro && !sub.mock_checkout && (
            <p className="muted small">
              Online checkout isn&apos;t set up on this server yet.
            </p>
          )}
          {sub?.mock_checkout && !sub.is_pro && (
            <p className="muted small">Demo mode: no card is charged.</p>
          )}
          {msg && <p className="success small">{msg}</p>}
          {err && (
            <p className="error small" role="alert">
              {err}
            </p>
          )}
        </section>
      </div>
    </div>
  );
}
