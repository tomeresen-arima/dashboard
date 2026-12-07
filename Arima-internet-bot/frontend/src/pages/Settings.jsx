import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";

const FREE_BOT = "arimasna22";

export default function SettingsPage({ me }) {
  const [s, setS] = useState(null);
  const [apiKey, setApiKey] = useState("");
  const [apiSecret, setApiSecret] = useState("");
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [bots, setBots] = useState([]);
  const isPro = !!me?.is_pro;

  useEffect(() => {
    Promise.all([api("/settings"), api("/bots")])
      .then(([st, bl]) => {
        setS(st);
        setBots(bl);
      })
      .catch((e) => setErr(e.message));
  }, []);

  async function save(e) {
    e.preventDefault();
    setMsg("");
    setErr("");
    if (s.live_trading && !window.confirm("Live trading places real orders with real money. Continue?")) {
      return;
    }
    setBusy(true);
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
      const updated = await api("/settings", { method: "PUT", body: JSON.stringify(body) });
      setS(updated);
      setApiKey("");
      setApiSecret("");
      setMsg("Settings saved.");
    } catch (e) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function clearKeys() {
    if (!window.confirm("Remove your stored exchange API key and secret?")) return;
    try {
      const updated = await api("/settings", {
        method: "PUT",
        body: JSON.stringify({ api_key: "", api_secret: "", live_trading: false }),
      });
      setS(updated);
      setMsg("API credentials removed.");
    } catch (e) {
      setErr(e.message);
    }
  }

  if (!s) return <p className="muted">{err || "Loading…"}</p>;

  const upd = (k, v) => setS({ ...s, [k]: v });

  return (
    <div className="dash">
      <div className="page-head">
        <div>
          <h1>Settings</h1>
          <p className="muted">Exchange connection, risk limits and automation.</p>
        </div>
      </div>

      <form className="settings" onSubmit={save}>
        <section className="card">
          <h2>Exchange</h2>
          <div className="form-grid">
            <label>
              Exchange
              <select value={s.exchange_name} onChange={(e) => upd("exchange_name", e.target.value)}>
                <option value="binance">Binance</option>
                <option value="coinbase">Coinbase</option>
                <option value="kraken">Kraken</option>
                <option value="bybit">Bybit</option>
                <option value="okx">OKX</option>
              </select>
            </label>
            <label className="check">
              <input type="checkbox" checked={s.testnet} onChange={(e) => upd("testnet", e.target.checked)} />
              Use testnet / sandbox
            </label>
            <label>
              API key {s.has_api_key && <span className="ok">stored</span>}
              <input
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                placeholder={s.has_api_key ? "Leave blank to keep current key" : ""}
                autoComplete="off"
                spellCheck={false}
              />
            </label>
            <label>
              API secret {s.has_api_key && <span className="ok">stored</span>}
              <input
                type="password"
                value={apiSecret}
                onChange={(e) => setApiSecret(e.target.value)}
                placeholder={s.has_api_key ? "Leave blank to keep current secret" : ""}
                autoComplete="new-password"
              />
            </label>
          </div>
          <p className="muted small">
            Secrets are encrypted at rest and never sent back to the browser.
            {s.has_api_key && (
              <>
                {" "}
                <button type="button" className="linklike danger" onClick={clearKeys}>
                  Remove stored keys
                </button>
              </>
            )}
          </p>
        </section>

        <section className="card">
          <h2>Risk</h2>
          <div className="form-grid">
            <label>
              Leverage: <span className="mono strong">{s.leverage}x</span>
              <input
                type="range"
                min={1}
                max={50}
                value={s.leverage}
                onChange={(e) => upd("leverage", e.target.value)}
              />
            </label>
            <label>
              Max open positions
              <input
                type="number"
                min={1}
                max={20}
                value={s.max_positions}
                onChange={(e) => upd("max_positions", e.target.value)}
              />
            </label>
          </div>
        </section>

        <section className="card">
          <div className="card-head">
            <h2>Automation</h2>
            {!isPro && (
              <Link to="/subscription" className="small">
                Pro unlocks these
              </Link>
            )}
          </div>
          <div className="form-grid">
            <label>
              Active bot
              <select value={s.active_bot} onChange={(e) => upd("active_bot", e.target.value)}>
                {bots.map((b) => (
                  <option key={b.id} value={b.id} disabled={!isPro && b.id !== FREE_BOT}>
                    {b.name}
                    {!isPro && b.id !== FREE_BOT ? " (Pro)" : ""}
                  </option>
                ))}
              </select>
            </label>
            <div className="stack">
              <label className="check">
                <input
                  type="checkbox"
                  checked={s.auto_trade}
                  disabled={!isPro && !s.auto_trade}
                  onChange={(e) => upd("auto_trade", e.target.checked)}
                />
                Auto-trade on signals
              </label>
              <label className="check">
                <input
                  type="checkbox"
                  checked={s.live_trading}
                  disabled={!isPro && !s.live_trading}
                  onChange={(e) => upd("live_trading", e.target.checked)}
                />
                Live trading (real orders)
              </label>
            </div>
          </div>
        </section>

        <div className="save-bar">
          <div aria-live="polite">
            {msg && <span className="success">{msg}</span>}
            {err && <span className="error">{err}</span>}
          </div>
          <button className="btn" type="submit" disabled={busy}>
            {busy ? "Saving…" : "Save settings"}
          </button>
        </div>
      </form>
    </div>
  );
}
