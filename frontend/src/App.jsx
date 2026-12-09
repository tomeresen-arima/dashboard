import React, { useEffect, useState } from "react";
import {
  Navigate,
  NavLink,
  Route,
  Routes,
  useNavigate,
} from "react-router-dom";
import { api } from "./api.js";
import Login from "./pages/Login.jsx";
import Dashboard from "./pages/Dashboard.jsx";
import BotsPage from "./pages/Bots.jsx";
import SettingsPage from "./pages/Settings.jsx";
import SubscriptionPage from "./pages/Subscription.jsx";
import TradesPage from "./pages/Trades.jsx";
import BacktestPage from "./pages/Backtest.jsx";

function Nav() {
  const navigate = useNavigate();
  const logout = async () => {
    try {
      await api("/auth/logout", { method: "POST" });
    } catch (_) {}
    navigate("/login");
  };
  return (
    <nav className="nav">
      <div className="brand">Arima&nbsp;Trading</div>
      <div className="links">
        <NavLink to="/" end>
          Dashboard
        </NavLink>
        <NavLink to="/bots">Bots</NavLink>
        <NavLink to="/backtest">Backtest</NavLink>
        <NavLink to="/trades">Trades</NavLink>
        <NavLink to="/settings">Settings</NavLink>
        <NavLink to="/subscription">Subscription</NavLink>
        <button className="linklike" onClick={logout}>
          Logout
        </button>
      </div>
    </nav>
  );
}

export default function App() {
  const [authed, setAuthed] = useState(false);
  const [ready, setReady] = useState(false);
  const [me, setMe] = useState(null);

  useEffect(() => {
    api("/auth/me")
      .then((m) => {
        setMe(m);
        setAuthed(true);
      })
      .catch(() => setAuthed(false))
      .finally(() => setReady(true));
  }, [authed]);

  if (!ready) return <div className="container muted">Loading…</div>;

  if (!authed) {
    return (
      <Routes>
        <Route
          path="*"
          element={<Login onSuccess={() => setAuthed(true)} />}
        />
      </Routes>
    );
  }

  return (
    <div className="app">
      <Nav />
      <header className="topbar">
        <div className="who">
          {me ? `${me.email} ${me.is_pro ? "· PRO" : "· Free"}` : ""}
        </div>
      </header>
      <main className="container">
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/bots" element={<BotsPage />} />
          <Route path="/trades" element={<TradesPage />} />
          <Route path="/backtest" element={<BacktestPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="/subscription" element={<SubscriptionPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
    </div>
  );
}