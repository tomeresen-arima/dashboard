import React, { useState } from "react";
import { api } from "../api.js";
import { usePolling } from "../usePolling.js";

export default function SubscriptionPage() {
  const { data: sub } = usePolling("/subscription", 15000);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  async function subscribe() {
    setBusy(true);
    setMsg("");
    try {
      const r = await api("/subscription/subscribe", {
        method: "POST",
        body: JSON.stringify({}),
      });
      setMsg(r.message);
    } catch (e) {
      setMsg(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid">
      <section className="card span2 center">
        <h2>Pro Subscription</h2>
        <div className="price">$1<span>/year</span></div>
        <ul className="features">
          <li>Run both AI bots (ArimaSNA22 &amp; CryptoLive7AI)</li>
          <li>Live price &amp; sentiment feeds</li>
          <li>Auto-trading with leverage &amp; position limits</li>
          <li>Encrypted exchange credential storage</li>
          <li>Profitability preview &amp; news headlines</li>
        </ul>
        {sub && (
          <p className="muted">
            Status: {sub.is_pro ? "PRO active" : "Free"}
            {sub.pro_expires_at ? ` · renews ${sub.pro_expires_at.slice(0, 10)}` : ""}
          </p>
        )}
        <button disabled={busy || sub?.is_pro} onClick={subscribe}>
          {sub?.is_pro ? "Already Pro" : busy ? "Processing…" : "Subscribe — $1/year"}
        </button>
        {msg && <p className="muted small">{msg}</p>}
        <p className="muted small">
          Demo checkout. For production, connect Stripe and verify payment on the
          server before granting Pro.
        </p>
      </section>
    </div>
  );
}