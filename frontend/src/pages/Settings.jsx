import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { COINS, Card, coin } from "../ui.jsx";

const EDITABLE = ["exchange_name", "testnet", "active_bot", "live_trading", "auto_trade", "symbols",
  "telegram_chat_id", "max_positions", "risk_pct", "max_position_pct", "daily_loss_limit_pct", "paper_balance", "fee_pct",
  "leverage", "preferred_asset", "default_amount_crypto", "default_amount_stocks", "default_amount_futures"];
const NUMERIC = ["max_positions", "risk_pct", "max_position_pct", "daily_loss_limit_pct", "paper_balance", "fee_pct",
  "leverage", "default_amount_crypto", "default_amount_stocks", "default_amount_futures"];

export default function SettingsPage({ showToast }) {
  const [s, setS] = useState(null);
  const [bots, setBots] = useState([]);
  const [secrets, setSecrets] = useState({ api_key: "", api_secret: "", telegram_token: "" });
  const [confirm, setConfirm] = useState("");
  const [totpEnabled, setTotpEnabled] = useState(false);
  const [msg, setMsg] = useState({ text: "", type: "" });

  useEffect(() => {
    Promise.all([api("/settings"), api("/bots"), api("/auth/me").catch(() => null)])
      .then(([st, bl, me]) => { setS(st); setBots(bl); setTotpEnabled(!!me?.totp_enabled); })
      .catch((e) => {
        setMsg({ text: e.message, type: "error" });
        if (showToast) showToast(e.message, "error", "Error loading settings");
      });
  }, []);

  if (!s) return <p className="muted">{msg.text || "Loading…"}</p>;
  const upd = (k, v) => setS({ ...s, [k]: v });
  const field = (k, label, hint, props = {}) => (
    <label>{label}
      <input type="number" step="any" required value={s[k]} onChange={(e) => upd(k, e.target.value)} {...props} />
      {hint && <small>{hint}</small>}
    </label>
  );
  const check = (k, label, disabled) => (
    <label className="check"><input type="checkbox" disabled={disabled} checked={s[k]} onChange={(e) => upd(k, e.target.checked)} />{label}</label>
  );
  const secret = (k, label, stored, type = "password") => (
    <label>{label} {stored && <span className="up">• stored</span>}
      <input type={type} autoComplete="new-password" value={secrets[k]} placeholder={stored ? "leave blank to keep" : ""}
        onChange={(e) => setSecrets({ ...secrets, [k]: e.target.value })} />
    </label>
  );

  async function save(e) {
    e.preventDefault();
    const body = Object.fromEntries(EDITABLE.map((k) => [k, NUMERIC.includes(k) ? Number(s[k]) : s[k]]));
    Object.entries(secrets).forEach(([k, v]) => { if (v) body[k] = v; });
    if (confirm) body[totpEnabled ? "confirm_code" : "confirm_password"] = confirm;
    try {
      setS(await api("/settings", { method: "PUT", body: JSON.stringify(body) }));
      setSecrets({ api_key: "", api_secret: "", telegram_token: "" });
      setConfirm("");
      setMsg({ text: "Settings saved.", type: "success" });
      if (showToast) showToast("Settings saved successfully!", "success", "Success");
    } catch (e) {
      setMsg({ text: e.message, type: "error" });
      if (showToast) showToast(e.message, "error", "Error saving settings");
    }
  }

  async function testConnection() {
    try {
      const res = await api("/settings/test-connection", { method: "POST" });
      setS(await api("/settings"));
      setMsg({ text: `Connected to ${res.exchange}: USDT balance ${Number(res.usdt_total).toFixed(2)}.`, type: "success" });
      if (showToast) showToast("Exchange connection OK", "success", "Exchange");
    } catch (e) {
      setMsg({ text: e.message, type: "error" });
      if (showToast) showToast(e.message, "error", "Exchange");
    }
  }

  async function testTelegram() {
    try {
      await api("/settings/telegram-test", { method: "POST" });
      setMsg({ text: "Test message sent.", type: "success" });
      if (showToast) showToast("Test message sent to Telegram!", "success", "Telegram");
    } catch (e) {
      setMsg({ text: e.message, type: "error" });
      if (showToast) showToast(e.message, "error", "Telegram error");
    }
  }

  return (
    <form className="grid" onSubmit={save}>
      <Card title="Strategy" wide>
        <div className="form-grid">
          <label>Bot
            <select value={s.active_bot} onChange={(e) => upd("active_bot", e.target.value)}>
              {bots.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
            </select>
          </label>
          <fieldset>
            <legend>Coins to trade</legend>
            {COINS.map((c) => (
              <label className="chip" key={c}>
                <input type="checkbox" checked={s.symbols.includes(c)}
                  onChange={(e) => upd("symbols", e.target.checked ? [...s.symbols, c] : s.symbols.filter((x) => x !== c))} />
                {coin(c)}
              </label>
            ))}
          </fieldset>
          {check("auto_trade", "Auto-trade on signals (Pro)")}
        </div>
      </Card>

      <Card title="Risk limits">
        {field("risk_pct", "Risk per trade (%)", "Loss if the stop is hit, as % of balance", { min: 0.1, max: 5 })}
        {field("max_position_pct", "Largest position (%)", "Share of balance in one coin", { min: 1, max: 100 })}
        {field("max_positions", "Max open positions", null, { min: 1, max: 20, step: 1 })}
        {field("daily_loss_limit_pct", "Daily loss limit (%)", "No new entries after losing this much today", { min: 0.5, max: 50 })}
        {field("paper_balance", "Paper starting balance (USDT)", null, { min: 10 })}
        {field("fee_pct", "Round-trip cost (%)", "Fees both ways plus slippage", { min: 0, max: 2 })}
      </Card>

      <Card title="Trading Preferences" wide>
        <div className="form-grid">
          <label>Preferred asset class
            <select value={s.preferred_asset || "crypto"} onChange={(e) => upd("preferred_asset", e.target.value)}>
              <option value="crypto">Crypto (spot)</option>
              <option value="stocks">Stocks (paper)</option>
              <option value="futures">Futures (paper, leveraged)</option>
            </select>
            <small>Your default market when placing manual orders.</small>
          </label>
          {field("default_amount_crypto", "Default crypto quantity", "Base amount, e.g. 0.01 for 0.01 BTC", { min: 0, step: "any" })}
          {field("default_amount_stocks", "Default stock quantity", "Shares, e.g. 5 for 5 shares", { min: 0, step: "any" })}
          {field("default_amount_futures", "Default futures quantity", "Base amount for futures orders", { min: 0, step: "any" })}
          {field("leverage", "Default futures leverage (x)", "Paper futures only, 1–125x", { min: 1, max: 125, step: 1 })}
        </div>
      </Card>

      <Card title="Exchange">
        <label>Exchange
          <select value={s.exchange_name} onChange={(e) => upd("exchange_name", e.target.value)}>
            <option value="binance">Binance</option><option value="coinbase">Coinbase</option>
            <option value="kraken">Kraken</option><option value="bybit">Bybit</option><option value="okx">OKX</option>
          </select>
        </label>
        {secret("api_key", "API key", s.has_api_key)}
        {secret("api_secret", "API secret", s.has_api_key)}
        {s.has_api_key && (
          <p className="muted small">
            Stored key: <code>{s.api_key_fingerprint || "set"}</code>
            {s.api_validated_at
              ? ` · validated ${new Date(s.api_validated_at).toLocaleString()}`
              : " · not yet validated"}
          </p>
        )}
        <label>{totpEnabled ? "2FA code" : "Current password"}
          <input type={totpEnabled ? "text" : "password"} autoComplete={totpEnabled ? "one-time-code" : "current-password"}
            value={confirm} onChange={(e) => setConfirm(e.target.value)} placeholder={totpEnabled ? "6-digit code or backup code" : ""} />
          <small>Required to change exchange keys or enable live trading.</small>
        </label>
        {check("testnet", "Use testnet / sandbox")}
        {check("live_trading", "Live trading (spot, real orders)", !s.live_allowed_by_server && !s.live_trading)}
        {!s.live_allowed_by_server && <p className="muted small">Live trading is off on this server. Set LIVE_TRADING_ENABLED=true to allow it.</p>}
        <p className="muted small">Give the key trade permission only, never withdrawal. Save keys first, then test the connection. If the exchange requires an IP allowlist, allow this server's egress IP.</p>
        <button type="button" className="ghost" onClick={testConnection}>Test connection</button>
      </Card>

      <Card title="Telegram alerts" wide>
        <div className="form-grid">
          {secret("telegram_token", "Bot token", s.has_telegram)}
          <label>Chat ID<input value={s.telegram_chat_id} onChange={(e) => upd("telegram_chat_id", e.target.value)} /></label>
        </div>
        <button type="button" className="ghost" onClick={testTelegram}>Send test message</button>
      </Card>

      <div className="savebar wide">
        <button type="submit">Save settings</button>
        {msg.text && <span className={msg.type} role="status">{msg.text}</span>}
        {msg.text.includes("Pro") && <Link to="/subscription">See Pro</Link>}
      </div>
    </form>
  );
}
