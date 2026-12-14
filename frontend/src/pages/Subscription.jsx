import React, { useState } from "react";
import { api } from "../api.js";
import { usePolling } from "../usePolling.js";
import { ShareButtons } from "../ui.jsx";

export default function SubscriptionPage({ authed, showToast, onLoginClick }) {
  const { data: sub } = usePolling(authed ? "/subscription" : null, 15000);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  async function subscribe() {
    if (!authed) {
      onLoginClick();
      return;
    }
    setBusy(true);
    setMsg("");
    try {
      const r = await api("/subscription/subscribe", {
        method: "POST",
        body: JSON.stringify({}),
      });
      setMsg(r.message);
      if (showToast) showToast("Pro subscription activated!", "success", "Success");
    } catch (e) {
      setMsg(e.message);
      if (showToast) showToast(e.message, "error", "Error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid">
      <section className="card wide center">
        <h2>Pro Subscription</h2>
        <div className="price">€1<span>/year</span></div>
        <p className="muted">As cheap as a coffee — Pro for the price of one coffee per year.</p>
        <ul className="features">
          <li>✓ All three trading strategies</li>
          <li>✓ Live price &amp; sentiment feeds</li>
          <li>✓ Auto-trading with stops &amp; risk limits</li>
          <li>✓ Encrypted exchange credential storage</li>
          <li>✓ Backtesting & performance analytics</li>
          <li>✓ ML model ensemble & regime detection</li>
          <li>✓ Telegram alerts & news integration</li>
          <li>✓ Stock trading capabilities</li>
        </ul>
        {!authed && (
          <p className="muted small">
            Login to subscribe and unlock Pro features
          </p>
        )}
        {sub && (
          <p className="muted">
            Status: {sub.is_pro ? "PRO active" : "Free"}
            {sub.pro_expires_at ? ` · renews ${sub.pro_expires_at.slice(0, 10)}` : ""}
          </p>
        )}
        <button disabled={busy || sub?.is_pro} onClick={subscribe}>
          {sub?.is_pro ? "Already Pro" : !authed ? "Login to Subscribe" : busy ? "Processing…" : "Subscribe — €1/year"}
        </button>
        {msg && <p className="muted small">{msg}</p>}
        <p className="muted small">
          Demo checkout. For production, connect Stripe and verify payment on the
          server before granting Pro.
        </p>
        <p className="muted" style={{ marginTop: 16 }}>Know a trader who'd like Pro for the price of a coffee? Share Arima:</p>
        <ShareButtons text="Arima Trading Pro is €1/year — as cheap as a coffee! Automated crypto & stock bots, screeners and analytics." />
      </section>
    </div>
  );
}