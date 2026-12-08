import React, { useEffect, useState } from "react";
import { api } from "../api.js";

export default function SettingsPage() {
  const [s, setS] = useState(null);
  const [apiKey, setApiKey] = useState("");
  const [apiSecret, setApiSecret] = useState("");
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [bots, setBots] = useState([]);
  const [showProModal, setShowProModal] = useState(false);

  async function load() {
    const [st, bl] = await Promise.all([api("/settings"), api("/bots")]);
    setS(st);
    setBots(bl);
  }
  useEffect(() => {
    load();
  }, []);

  async function save(e) {
    e?.preventDefault();
    setMsg("");
    setErr("");
    try {
      const body = {
        exchange_name: s.exchange_name,
        testnet: s.testnet,
        leverage: Number(s.leverage),
        max_positions: Number(s.max_positions),
        active_bot: s.active_bot,
        live_trading: s.live_trading,
        auto_trade: s.auto_trade,
      };
      if (apiKey) body.api_key = apiKey;
      if (apiSecret) body.api_secret = apiSecret;
      const updated = await api("/settings", {
        method: "PUT",
        body: JSON.stringify(body),
      });
      setS(updated);
      setApiKey("");
      setApiSecret("");
      setMsg("Settings saved.");
    } catch (e) {
      const isPro = e.message.includes("402") || e.message.includes("Pro");
      if (isPro) {
        setShowProModal(true);
        setErr("");
      } else {
        setErr(e.message);
      }
    }
  }

  if (!s) return <p className="muted">Loading…</p>;

  const upd = (k, v) => setS({ ...s, [k]: v });

  return (
    <>
      <form className="card span2" onSubmit={save}>
      <h2>
        Settings
        <span
          className={`badge ${s.live_trading ? "bearish" : "bullish"}`}
          style={{ fontSize: "0.75em", marginLeft: "8px" }}
        >
          {s.live_trading ? "LIVE" : "PAPER"}
        </span>
      </h2>
      <div className="form-grid">
        <label>
          Exchange
          <select
            value={s.exchange_name}
            onChange={(e) => upd("exchange_name", e.target.value)}
          >
            <option value="binance">Binance</option>
            <option value="coinbase">Coinbase</option>
            <option value="kraken">Kraken</option>
            <option value="bybit">Bybit</option>
            <option value="okx">OKX</option>
          </select>
        </label>

        <label className="check">
          <input
            type="checkbox"
            checked={s.testnet}
            onChange={(e) => upd("testnet", e.target.checked)}
          />
          Use testnet / sandbox
        </label>

        <label>
          API Key {s.has_api_key && <span className="ok">• stored</span>}
          <input
            value={apiKey}
            onChange={(e) => setApiKey(e.target.value)}
            placeholder={s.has_api_key ? "leave blank to keep" : ""}
            autoComplete="off"
          />
        </label>

        <label>
          API Secret {s.has_api_key && <span className="ok">• stored</span>}
          <input
            type="password"
            value={apiSecret}
            onChange={(e) => setApiSecret(e.target.value)}
            placeholder={s.has_api_key ? "leave blank to keep" : ""}
            autoComplete="off"
          />
        </label>

        <label>
          Leverage
          <input
            type="number"
            min={1}
            max={50}
            value={s.leverage}
            onChange={(e) => upd("leverage", e.target.value)}
          />
        </label>

        <label>
          Max positions
          <input
            type="number"
            min={1}
            max={20}
            value={s.max_positions}
            onChange={(e) => upd("max_positions", e.target.value)}
          />
        </label>

        <label>
          Trading bot
          <select
            value={s.active_bot}
            onChange={(e) => upd("active_bot", e.target.value)}
          >
            {bots.map((b) => (
              <option key={b.id} value={b.id}>
                {b.name}
              </option>
            ))}
          </select>
        </label>

        <label className="check">
          <input
            type="checkbox"
            checked={s.live_trading}
            onChange={(e) => upd("live_trading", e.target.checked)}
          />
          Live trading (real orders)
        </label>

        <label className="check">
          <input
            type="checkbox"
            checked={s.auto_trade}
            onChange={(e) => upd("auto_trade", e.target.checked)}
          />
          Auto-trade on signals
        </label>
      </div>

      {msg && <div className="success">{msg}</div>}
      {err && <div className="error">{err}</div>}
      <button type="submit">Save</button>
      <p className="muted small">
        API secrets are encrypted at rest (Fernet) and never returned to the
        browser. Live trading places real orders — use testnet first.
      </p>
      </form>

      {showProModal && (
        <div className="modal-overlay" onClick={() => setShowProModal(false)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <h2>Pro Subscription Required</h2>
            <p>
              Live trading and auto-trading are Pro features ($1/year). Upgrade to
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
      )}
    </>
  );
}