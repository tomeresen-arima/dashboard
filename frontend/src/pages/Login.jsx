import React, { useState } from "react";
import { api } from "../api.js";

export default function Login({ onSuccess }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [mode, setMode] = useState("login");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setErr("");
    setBusy(true);
    try {
      await api(`/auth/${mode}`, {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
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
          <span className="muted small">Dashboard</span>
          <span className="muted small">Bots</span>
          <span className="muted small">Trades</span>
          <span className="muted small">Stocks</span>
          <span className="muted small">Settings</span>
          <span className="muted small">Subscription</span>
        </div>
      </nav>
      <form className="card auth" onSubmit={submit}>
        <h1>Welcome to Arima</h1>
        <p className="muted">
          Rule-based crypto & stock signals · stops and risk limits · $1/year Pro
        </p>
        <label>
          Email
          <input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
          />
        </label>
        <label>
          Password
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            minLength={8}
          />
        </label>
        {err && <div className="error">{err}</div>}
        <button disabled={busy} type="submit">
          {busy ? "…" : mode === "login" ? "Log in" : "Create account"}
        </button>
        <div className="switch">
          {mode === "login" ? (
            <span>
              No account?{" "}
              <button
                type="button"
                className="linklike"
                onClick={() => setMode("register")}
              >
                Register
              </button>
            </span>
          ) : (
            <span>
              Have an account?{" "}
              <button
                type="button"
                className="linklike"
                onClick={() => setMode("login")}
              >
                Log in
              </button>
            </span>
          )}
        </div>
      </form>
    </div>
  );
}