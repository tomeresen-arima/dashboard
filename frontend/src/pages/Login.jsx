import React, { useState } from "react";
import { api } from "../api.js";
import { useT } from "../i18n/index.jsx";

export default function Login({ onSuccess }) {
  const t = useT();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [mode, setMode] = useState("login");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [challenge, setChallenge] = useState("");
  const [code, setCode] = useState("");

  async function submit(e) {
    e.preventDefault();
    setErr("");
    setBusy(true);
    try {
      if (challenge) {
        await api("/auth/2fa/verify", {
          method: "POST",
          body: JSON.stringify({ challenge_token: challenge, code }),
        });
        onSuccess();
        return;
      }
      const res = await api(`/auth/${mode}`, {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      if (res?.requires_2fa) {
        setChallenge(res.challenge_token);
        setCode("");
        return;
      }
      onSuccess();
    } catch (e) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-wrap">
      <nav className="auth-nav">
        <span className="brand">Arima Trading</span>
        <div className="auth-nav-links">
          <span className="muted small">{t("Dashboard")}</span>
          <span className="muted small">{t("Bots")}</span>
          <span className="muted small">{t("Trades")}</span>
          <span className="muted small">{t("Stocks")}</span>
          <span className="muted small">{t("Settings")}</span>
          <span className="muted small">{t("Subscription")}</span>
        </div>
      </nav>
      <form className="card auth" onSubmit={submit}>
        <h1>{t("Welcome to Arima")}</h1>
        <p className="muted">
          {t("Rule-based crypto & stock signals · stops and risk limits · €1/year Pro, as cheap as a coffee")}
        </p>
        {!challenge && (
          <label>
            {t("Email")}
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </label>
        )}
        {challenge ? (
          <label>
            {t("Authenticator code")}
            <input
              value={code}
              onChange={(e) => setCode(e.target.value)}
              inputMode="text"
              autoComplete="one-time-code"
              placeholder={t("6-digit code or backup code")}
              required
            />
            <small>{t("Enter the 6-digit code from your authenticator app, or a backup code.")}</small>
          </label>
        ) : (
          <label>
            {t("Password")}
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              minLength={8}
            />
          </label>
        )}
        {err && <div className="error">{err}</div>}
        <button disabled={busy} type="submit">
          {busy ? "…" : challenge ? t("Verify & log in") : mode === "login" ? t("Log in") : t("Create account")}
        </button>
        <div className="switch">
          {challenge ? (
            <button
              type="button"
              className="linklike"
              onClick={() => { setChallenge(""); setCode(""); setErr(""); }}
            >
              {t("← Back to login")}
            </button>
          ) : mode === "login" ? (
            <span>
              {t("No account?")}{" "}
              <button
                type="button"
                className="linklike"
                onClick={() => setMode("register")}
              >
                {t("Register")}
              </button>
            </span>
          ) : (
            <span>
              {t("Have an account?")}{" "}
              <button
                type="button"
                className="linklike"
                onClick={() => setMode("login")}
              >
                {t("Log in")}
              </button>
            </span>
          )}
        </div>
      </form>
    </div>
  );
}