import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { COINS, Card, coin } from "../ui.jsx";
import { useT } from "../i18n/index.jsx";

const EDITABLE = ["exchange_name", "testnet", "active_bot", "live_trading", "auto_trade", "symbols",
  "telegram_chat_id", "max_positions", "risk_pct", "max_position_pct", "daily_loss_limit_pct", "paper_balance", "fee_pct",
  "leverage", "preferred_asset", "default_amount_crypto", "default_amount_stocks", "default_amount_futures"];
const NUMERIC = ["max_positions", "risk_pct", "max_position_pct", "daily_loss_limit_pct", "paper_balance", "fee_pct",
  "leverage", "default_amount_crypto", "default_amount_stocks", "default_amount_futures"];

export default function SettingsPage({ showToast }) {
  const t = useT();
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
        if (showToast) showToast(e.message, "error", t("Error loading settings"));
      });
  }, []);

  if (!s) return <p className="muted">{msg.text || t("Loading…")}</p>;
  const upd = (k, v) => setS({ ...s, [k]: v });
  const field = (k, label, hint, props = {}) => (
    <label>{t(label)}
      <input type="number" step="any" required value={s[k]} onChange={(e) => upd(k, e.target.value)} {...props} />
      {hint && <small>{t(hint)}</small>}
    </label>
  );
  const check = (k, label, disabled) => (
    <label className="check"><input type="checkbox" disabled={disabled} checked={s[k]} onChange={(e) => upd(k, e.target.checked)} />{t(label)}</label>
  );
  const secret = (k, label, stored, type = "password") => (
    <label>{t(label)} {stored && <span className="up">• {t("stored")}</span>}
      <input type={type} autoComplete="new-password" value={secrets[k]} placeholder={stored ? t("leave blank to keep") : ""}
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
      setMsg({ text: t("Settings saved."), type: "success" });
      if (showToast) showToast(t("Settings saved successfully!"), "success", t("Success"));
    } catch (e) {
      setMsg({ text: e.message, type: "error" });
      if (showToast) showToast(e.message, "error", t("Error saving settings"));
    }
  }

  async function testConnection() {
    try {
      const res = await api("/settings/test-connection", { method: "POST" });
      setS(await api("/settings"));
      setMsg({ text: t("Connected to {{exchange}}: USDT balance {{balance}}.", { exchange: res.exchange, balance: Number(res.usdt_total).toFixed(2) }), type: "success" });
      if (showToast) showToast(t("Exchange connection OK"), "success", t("Exchange"));
    } catch (e) {
      setMsg({ text: e.message, type: "error" });
      if (showToast) showToast(e.message, "error", t("Exchange"));
    }
  }

  async function testTelegram() {
    try {
      await api("/settings/telegram-test", { method: "POST" });
      setMsg({ text: t("Test message sent."), type: "success" });
      if (showToast) showToast(t("Test message sent to Telegram!"), "success", "Telegram");
    } catch (e) {
      setMsg({ text: e.message, type: "error" });
      if (showToast) showToast(e.message, "error", t("Telegram error"));
    }
  }

  return (
    <form className="grid" onSubmit={save}>
      <Card title={t("Strategy")} wide>
        <div className="form-grid">
          <label>{t("Bot")}
            <select value={s.active_bot} onChange={(e) => upd("active_bot", e.target.value)}>
              {bots.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
            </select>
          </label>
          <fieldset>
            <legend>{t("Coins to trade")}</legend>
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

      <Card title={t("Risk limits")}>
        {field("risk_pct", "Risk per trade (%)", "Loss if the stop is hit, as % of balance", { min: 0.1, max: 5 })}
        {field("max_position_pct", "Largest position (%)", "Share of balance in one coin", { min: 1, max: 100 })}
        {field("max_positions", "Max open positions", null, { min: 1, max: 20, step: 1 })}
        {field("daily_loss_limit_pct", "Daily loss limit (%)", "No new entries after losing this much today", { min: 0.5, max: 50 })}
        {field("paper_balance", "Paper starting balance (USDT)", null, { min: 10 })}
        {field("fee_pct", "Round-trip cost (%)", "Fees both ways plus slippage", { min: 0, max: 2 })}
      </Card>

      <Card title={t("Trading Preferences")} wide>
        <div className="form-grid">
          <label>{t("Preferred asset class")}
            <select value={s.preferred_asset || "crypto"} onChange={(e) => upd("preferred_asset", e.target.value)}>
              <option value="crypto">{t("Crypto (spot)")}</option>
              <option value="stocks">{t("Stocks (paper)")}</option>
              <option value="futures">{t("Futures (paper, leveraged)")}</option>
            </select>
            <small>{t("Your default market when placing manual orders.")}</small>
          </label>
          {field("default_amount_crypto", "Default crypto quantity", "Base amount, e.g. 0.01 for 0.01 BTC", { min: 0, step: "any" })}
          {field("default_amount_stocks", "Default stock quantity", "Shares, e.g. 5 for 5 shares", { min: 0, step: "any" })}
          {field("default_amount_futures", "Default futures quantity", "Base amount for futures orders", { min: 0, step: "any" })}
          {field("leverage", "Default futures leverage (x)", "Paper futures only, 1–125x", { min: 1, max: 125, step: 1 })}
        </div>
      </Card>

      <Card title={t("Exchange")}>
        <label>{t("Exchange")}
          <select value={s.exchange_name} onChange={(e) => upd("exchange_name", e.target.value)}>
            <option value="binance">Binance</option><option value="coinbase">Coinbase</option>
            <option value="kraken">Kraken</option><option value="bybit">Bybit</option><option value="okx">OKX</option>
          </select>
        </label>
        {secret("api_key", "API key", s.has_api_key)}
        {secret("api_secret", "API secret", s.has_api_key)}
        {s.has_api_key && (
          <p className="muted small">
            {t("Stored key")}: <code>{s.api_key_fingerprint || t("set")}</code>
            {s.api_validated_at
              ? ` · ${t("validated")} ${new Date(s.api_validated_at).toLocaleString()}`
              : ` · ${t("not yet validated")}`}
          </p>
        )}
        <label>{totpEnabled ? t("2FA code") : t("Current password")}
          <input type={totpEnabled ? "text" : "password"} autoComplete={totpEnabled ? "one-time-code" : "current-password"}
            value={confirm} onChange={(e) => setConfirm(e.target.value)} placeholder={totpEnabled ? t("6-digit code or backup code") : ""} />
          <small>{t("Required to change exchange keys or enable live trading.")}</small>
        </label>
        {check("testnet", "Use testnet / sandbox")}
        {check("live_trading", "Live trading (spot, real orders)", !s.live_allowed_by_server && !s.live_trading)}
        {!s.live_allowed_by_server && <p className="muted small">{t("Live trading is off on this server. Set LIVE_TRADING_ENABLED=true to allow it.")}</p>}
        <p className="muted small">{t("Give the key trade permission only, never withdrawal. Save keys first, then test the connection. If the exchange requires an IP allowlist, allow this server's egress IP.")}</p>
        <button type="button" className="ghost" onClick={testConnection}>{t("Test connection")}</button>
      </Card>

      <Card title={t("Telegram alerts")} wide>
        <div className="form-grid">
          {secret("telegram_token", "Bot token", s.has_telegram)}
          <label>{t("Chat ID")}<input value={s.telegram_chat_id} onChange={(e) => upd("telegram_chat_id", e.target.value)} /></label>
        </div>
        <button type="button" className="ghost" onClick={testTelegram}>{t("Send test message")}</button>
      </Card>

      <div className="savebar wide">
        <button type="submit">{t("Save settings")}</button>
        {msg.text && <span className={msg.type} role="status">{msg.text}</span>}
        {msg.text.includes("Pro") && <Link to="/subscription">{t("See Pro")}</Link>}
      </div>
    </form>
  );
}
