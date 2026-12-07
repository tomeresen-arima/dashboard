import React, { useState } from "react";
import { api } from "../api.js";
import TickerTape from "../TickerTape.jsx";

export default function Login({ onSuccess }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [mode, setMode] = useState("login");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const isLogin = mode === "login";

  async function submit(e) {
    e.preventDefault();
    setErr("");
    setBusy(true);
    try {
      await api(`/auth/${mode}`, {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      await onSuccess();
    } catch (e) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-page">
      <TickerTape />
      <main className="auth-wrap">
        <div className="auth-intro">
          <span className="brand">
            <span className="brand-mark" aria-hidden="true">A</span>
            Arima Trading
          </span>
          <h1 className="text-balance">Signal-driven crypto trading, on your terms.</h1>
          <p className="muted">
            Two bots watch price and sentiment around the clock. Practice with
            paper trades, then go live on your own exchange keys.
          </p>
        </div>

        <form className="card auth" onSubmit={submit} noValidate={false}>
          <h2>{isLogin ? "Log in" : "Create your account"}</h2>
          <label>
            Email
            <input
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </label>
          <label>
            Password
            <input
              type="password"
              autoComplete={isLogin ? "current-password" : "new-password"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              minLength={8}
              maxLength={72}
              aria-describedby={isLogin ? undefined : "pw-hint"}
            />
          </label>
          {!isLogin && (
            <p id="pw-hint" className="muted small">
              At least 8 characters, with a letter and a number.
            </p>
          )}
          {err && (
            <p className="error" role="alert">
              {err}
            </p>
          )}
          <button className="btn block" disabled={busy} type="submit">
            {busy ? "Please wait…" : isLogin ? "Log in" : "Create account"}
          </button>
          <p className="switch muted">
            {isLogin ? "New here?" : "Already have an account?"}{" "}
            <button
              type="button"
              className="linklike"
              onClick={() => {
                setErr("");
                setMode(isLogin ? "register" : "login");
              }}
            >
              {isLogin ? "Create an account" : "Log in"}
            </button>
          </p>
        </form>
      </main>
    </div>
  );
}
