import React, { useCallback, useEffect, useState } from "react";
import { Navigate, NavLink, Route, Routes, useNavigate } from "react-router-dom";
import { api } from "./api.js";
import Login from "./pages/Login.jsx";
import Dashboard from "./pages/Dashboard.jsx";
import BotsPage from "./pages/Bots.jsx";
import SettingsPage from "./pages/Settings.jsx";
import SubscriptionPage from "./pages/Subscription.jsx";
import TradesPage from "./pages/Trades.jsx";
import TickerTape from "./TickerTape.jsx";

const LINKS = [
  { to: "/", label: "Overview", end: true },
  { to: "/trades", label: "Trades" },
  { to: "/bots", label: "Bots" },
  { to: "/settings", label: "Settings" },
  { to: "/subscription", label: "Plan" },
];

function Nav({ me, onLogout }) {
  return (
    <header className="nav">
      <div className="nav-inner">
        <NavLink to="/" className="brand" aria-label="Arima Trading home">
          <span className="brand-mark" aria-hidden="true">A</span>
          Arima Trading
        </NavLink>
        <nav aria-label="Main" className="links">
          {LINKS.map((l) => (
            <NavLink key={l.to} to={l.to} end={l.end}>
              {l.label}
            </NavLink>
          ))}
        </nav>
        <div className="who">
          {me && (
            <>
              <span className="who-email">{me.email}</span>
              <span className={`tier ${me.is_pro ? "pro" : ""}`}>
                {me.is_pro ? "Pro" : "Free"}
              </span>
            </>
          )}
          <button type="button" className="btn ghost sm" onClick={onLogout}>
            Log out
          </button>
        </div>
      </div>
      <TickerTape />
    </header>
  );
}

export default function App() {
  const [me, setMe] = useState(null);
  const [ready, setReady] = useState(false);
  const navigate = useNavigate();

  const refreshMe = useCallback(async () => {
    try {
      setMe(await api("/auth/me"));
    } catch {
      setMe(null);
    } finally {
      setReady(true);
    }
  }, []);

  useEffect(() => {
    refreshMe();
  }, [refreshMe]);

  const logout = async () => {
    try {
      await api("/auth/logout", { method: "POST" });
    } catch {}
    setMe(null);
    navigate("/", { replace: true });
  };

  if (!ready) {
    return (
      <div className="boot" role="status">
        Loading…
      </div>
    );
  }

  if (!me) {
    return <Login onSuccess={refreshMe} />;
  }

  return (
    <div className="app">
      <Nav me={me} onLogout={logout} />
      <main className="container">
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/bots" element={<BotsPage />} />
          <Route path="/trades" element={<TradesPage />} />
          <Route path="/settings" element={<SettingsPage me={me} />} />
          <Route
            path="/subscription"
            element={<SubscriptionPage onChange={refreshMe} />}
          />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
    </div>
  );
}
