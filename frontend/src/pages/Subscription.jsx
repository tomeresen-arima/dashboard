import React, { useEffect, useState } from "react";
import { api } from "../api.js";
import { usePolling } from "../usePolling.js";
import { ShareButtons } from "../ui.jsx";
import { useT } from "../i18n/index.jsx";

const STATUS_PILL = {
  pending: "",
  submitted: "buy",
  paid: "buy",
  expired: "sell",
};

export default function SubscriptionPage({ authed, showToast, onLoginClick }) {
  const t = useT();
  const { data: sub } = usePolling(authed ? "/subscription" : null, 15000);
  const { data: methods } = usePolling(authed ? "/subscription/payments/methods" : null, 60000);
  const [orders, setOrders] = useState([]);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const [payMethod, setPayMethod] = useState(""); // manual | nowpayments | btcpay
  const [coin, setCoin] = useState("");
  const [txid, setTxid] = useState("");
  const [order, setOrder] = useState(null);

  const hasPayments = methods && (methods.manual_coins?.length || methods.nowpayments || methods.btcpay);

  async function refreshOrders() {
    try {
      const list = await api("/subscription/payments");
      setOrders(list);
      const active = list.find((o) => o.status === "pending" || o.status === "submitted");
      setOrder(active || null);
      return active || null;
    } catch {
      return null;
    }
  }

  useEffect(() => {
    if (authed && hasPayments) refreshOrders();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [authed, hasPayments]);

  // Poll order status while a payment is in flight.
  useEffect(() => {
    if (!order) return;
    const iv = setInterval(async () => {
      const active = await refreshOrders();
      if (!active) clearInterval(iv);
    }, 15000);
    return () => clearInterval(iv);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [order?.id, order?.status]);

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
      if (showToast) showToast(t("Pro subscription activated!"), "success", t("Success"));
    } catch (e) {
      setMsg(e.message);
      if (showToast) showToast(e.message, "error", t("Error"));
    } finally {
      setBusy(false);
    }
  }

  async function startPayment() {
    setBusy(true);
    setMsg("");
    try {
      const r = await api("/subscription/payments", {
        method: "POST",
        body: JSON.stringify({ method: payMethod, coin: payMethod === "manual" ? coin : null }),
      });
      setOrder(r);
      if (showToast) showToast(t("Payment order created"), "success", t("Success"));
    } catch (e) {
      setMsg(e.message);
      if (showToast) showToast(e.message, "error", t("Error"));
    } finally {
      setBusy(false);
    }
  }

  async function submitTxid() {
    if (!order || !txid.trim()) return;
    setBusy(true);
    try {
      const r = await api(`/subscription/payments/${order.id}/submit`, {
        method: "POST",
        body: JSON.stringify({ txid: txid.trim() }),
      });
      setOrder(r);
      if (showToast) showToast(t("Transaction submitted — awaiting confirmation"), "success", t("Success"));
    } catch (e) {
      setMsg(e.message);
      if (showToast) showToast(e.message, "error", t("Error"));
    } finally {
      setBusy(false);
    }
  }

  const manualReady = payMethod === "manual" && coin;
  const gatewayReady = (payMethod === "nowpayments" && methods?.nowpayments) ||
    (payMethod === "btcpay" && methods?.btcpay);

  return (
    <div className="grid">
      <section className="card wide center">
        <h2>{t("Pro Subscription")}</h2>
        <div className="price">€1<span>{t("/year")}</span></div>
        <p className="muted">{t("As cheap as a coffee — Pro for the price of one coffee per year.")}</p>
        <ul className="features">
          <li>✓ {t("All three trading strategies")}</li>
          <li>✓ {t("Live price & sentiment feeds")}</li>
          <li>✓ {t("Auto-trading with stops & risk limits")}</li>
          <li>✓ {t("Encrypted exchange credential storage")}</li>
          <li>✓ {t("Backtesting & performance analytics")}</li>
          <li>✓ {t("ML model ensemble & regime detection")}</li>
          <li>✓ {t("Telegram alerts & news integration")}</li>
          <li>✓ {t("Stock trading capabilities")}</li>
        </ul>
        {!authed && (
          <p className="muted small">
            {t("Login to subscribe and unlock Pro features")}
          </p>
        )}
        {sub && (
          <p className="muted">
            {t("Status")}: {sub.is_pro ? t("PRO active") : t("Free")}
            {sub.pro_expires_at ? ` · ${t("renews")} ${sub.pro_expires_at.slice(0, 10)}` : ""}
          </p>
        )}

        {authed && hasPayments && !sub?.is_pro && !order && (
          <div className="form-grid" style={{ maxWidth: 420, margin: "0 auto", textAlign: "left" }}>
            <label>{t("Payment method")}
              <select value={payMethod} onChange={(e) => setPayMethod(e.target.value)}>
                <option value="">{t("Choose…")}</option>
                {methods.manual_coins?.length > 0 && <option value="manual">{t("Crypto — direct transfer")}</option>}
                {methods.nowpayments && <option value="nowpayments">{t("Crypto — NOWPayments")}</option>}
                {methods.btcpay && <option value="btcpay">{t("Crypto — BTCPay")}</option>}
              </select>
            </label>
            {payMethod === "manual" && (
              <label>{t("Coin")}
                <select value={coin} onChange={(e) => setCoin(e.target.value)}>
                  <option value="">{t("Choose…")}</option>
                  {methods.manual_coins.map((c) => <option key={c} value={c}>{c}</option>)}
                </select>
              </label>
            )}
            {(manualReady || gatewayReady) && (
              <button disabled={busy} onClick={startPayment}>
                {busy ? t("Processing…") : t("Continue to payment")}
              </button>
            )}
            {payMethod === "manual" && (
              <p className="muted small">
                {t("Send the exact amount shown to the address, include the memo if your wallet supports it, then paste the transaction ID below.")}
              </p>
            )}
          </div>
        )}

        {order && !sub?.is_pro && (
          <div className="form-grid" style={{ maxWidth: 560, margin: "16px auto 0", textAlign: "left" }}>
            <p>
              {t("Order")} #{order.id} · {order.method.toUpperCase()}
              {order.coin ? ` · ${order.coin}` : ""} ·{" "}
              <span className={`pill ${STATUS_PILL[order.status] ?? ""}`}>{t(order.status)}</span>
            </p>
            {order.status === "pending" && order.method === "manual" && (
              <>
                <label>{t("Send exactly")}
                  <input readOnly value={`${order.amount_crypto} ${order.coin}`} onFocus={(e) => e.target.select()} />
                </label>
                <label>{t("To address")}
                  <input readOnly value={order.address} onFocus={(e) => e.target.select()} />
                </label>
                {order.memo && (
                  <label>{t("Memo / tag")}
                    <input readOnly value={order.memo} onFocus={(e) => e.target.select()} />
                  </label>
                )}
                <label>{t("Transaction ID (txid)")}
                  <input value={txid} onChange={(e) => setTxid(e.target.value)} placeholder={t("Paste txid after sending")} />
                </label>
                <button disabled={busy || !txid.trim()} onClick={submitTxid}>
                  {t("I've sent — submit txid")}
                </button>
              </>
            )}
            {order.status === "pending" && order.pay_url && (
              <p>
                <a className="btn-primary" href={order.pay_url} target="_blank" rel="noreferrer">
                  {t("Pay now")}
                </a>{" "}
                <span className="muted small">{t("Complete payment on the provider page — Pro activates automatically.")}</span>
              </p>
            )}
            {order.status === "submitted" && (
              <p className="muted">{t("Transaction submitted — awaiting confirmation. This page updates automatically.")}</p>
            )}
            {order.status === "paid" && (
              <p className="up">{t("Payment confirmed — Pro activated!")}</p>
            )}
            {order.status === "expired" && (
              <p className="down">{t("This order expired. Start a new payment.")}</p>
            )}
          </div>
        )}

        {authed && !hasPayments && (
          <button disabled={busy || sub?.is_pro} onClick={subscribe}>
            {sub?.is_pro ? t("Already Pro") : busy ? t("Processing…") : t("Subscribe — €1/year")}
          </button>
        )}
        {sub?.is_pro && <p className="up">{t("PRO active")}</p>}
        {msg && <p className="muted small">{msg}</p>}
        <p className="muted small">
          {t("Crypto payments are accepted. Manual transfers are confirmed by the operator after the transaction is verified on-chain.")}
        </p>
        <p className="muted" style={{ marginTop: 16 }}>{t("Know a trader who'd like Pro for the price of a coffee? Share Arima:")}</p>
        <ShareButtons text={t("Arima Trading Pro is €1/year — as cheap as a coffee! Automated crypto & stock bots, screeners and analytics.")} />
      </section>
    </div>
  );
}
