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
import StocksPage from "./pages/Stocks.jsx";
import BacktestPage from "./pages/Backtest.jsx";
import { TickerBanner } from "./ui.jsx";

// Toast notification system
let toastId = 0;
export function showToast(message, type = "info", title = "") {
  const id = ++toastId;
  const container = document.getElementById("toast-container") || createToastContainer();
  const toast = document.createElement("div");
  toast.className = `toast ${type}`;
  toast.innerHTML = title ? `<div class="toast-title">${title}</div><div class="toast-message">${message}</div>` : `<div class="toast-message">${message}</div>`;
  container.appendChild(toast);
  setTimeout(() => {
    toast.style.animation = "slideOut 0.3s ease-out forwards";
    setTimeout(() => toast.remove(), 300);
  }, 5000);
}

function createToastContainer() {
  const container = document.createElement("div");
  container.id = "toast-container";
  container.className = "toast-container";
  document.body.appendChild(container);
  return container;
}

function Nav({ authed, me, onLoginClick, onLogout }) {
  const navigate = useNavigate();
  return (
    <nav className="nav">
      <div className="brand">Arima&nbsp;Trading</div>
      <div className="links">
        <NavLink to="/" end>
          Dashboard
        </NavLink>
        <NavLink to="/bots">Bots</NavLink>
        <NavLink to="/trades">Trades</NavLink>
        <NavLink to="/stocks">Stocks</NavLink>
        <NavLink to="/backtest">Backtest</NavLink>
        {authed && <NavLink to="/settings">Settings</NavLink>}
        {authed && <NavLink to="/subscription">Subscription</NavLink>}
        {authed ? (
          <>
            <span className="muted small">{me?.email}</span>
            <button className="linklike" onClick={onLogout}>
              Logout
            </button>
          </>
        ) : (
          <button className="btn-primary" onClick={onLoginClick}>
            Login
          </button>
        )}
      </div>
    </nav>
  );
}

export default function App() {
  const [authed, setAuthed] = useState(false);
  const [ready, setReady] = useState(false);
  const [me, setMe] = useState(null);
  const [showLogin, setShowLogin] = useState(false);
  const [tickerItems, setTickerItems] = useState([]);

  const checkAuth = () => {
    api("/auth/me")
      .then((m) => {
        setMe(m);
        setAuthed(true);
      })
      .catch(() => setAuthed(false))
      .finally(() => setReady(true));
  };

  useEffect(() => {
    checkAuth();
    loadTickerData();
    // Refresh ticker data every 30 seconds
    const tickerInterval = setInterval(loadTickerData, 30000);
    return () => clearInterval(tickerInterval);
  }, []);

  const loadTickerData = async () => {
    try {
      const [prices, sentiment, news] = await Promise.all([
        api("/market/prices"),
        api("/market/sentiment"),
        api("/market/news"),
      ]);

      const items = [];

      // Add price items
      prices?.slice(0, 3).forEach((p) => {
        items.push({
          type: "price",
          symbol: p.symbol.replace("/USDT", ""),
          price: p.price,
          change: p.change_24h,
        });
      });

      // Add sentiment items
      sentiment?.slice(0, 2).forEach((s) => {
        items.push({
          type: "sentiment",
          symbol: s.symbol.replace("/USDT", ""),
          label: s.label,
          score: s.score,
        });
      });

      // Add news items
      news?.slice(0, 3).forEach((n) => {
        items.push({
          type: "news",
          title: n.title,
          source: n.source,
        });
      });

      setTickerItems(items);
    } catch (e) {
      console.error("Failed to load ticker data:", e);
    }
  };

  const handleLoginSuccess = () => {
    setAuthed(true);
    setShowLogin(false);
    checkAuth();
    showToast("Successfully logged in!", "success", "Welcome back");
  };

  const handleLogout = async () => {
    try {
      await api("/auth/logout", { method: "POST" });
    } catch (_) {}
    setAuthed(false);
    setMe(null);
    showToast("Logged out successfully", "info");
  };

  if (!ready) return <div className="container muted">Loading…</div>;

  return (
    <div className="app">
      <Nav
        authed={authed}
        me={me}
        onLoginClick={() => setShowLogin(true)}
        onLogout={handleLogout}
      />
      <TickerBanner items={tickerItems} speed={45} />
      {authed && (
        <header className="topbar">
          <div className="who">
            {me ? `${me.email} ${me.is_pro ? "· PRO" : "· Free"}` : ""}
          </div>
        </header>
      )}
      <main className="container">
        <Routes>
          <Route path="/" element={<Dashboard authed={authed} showToast={showToast} />} />
          <Route path="/bots" element={<BotsPage authed={authed} showToast={showToast} />} />
          <Route path="/trades" element={<TradesPage authed={authed} showToast={showToast} />} />
          <Route path="/stocks" element={<StocksPage authed={authed} showToast={showToast} />} />
          <Route path="/backtest" element={<BacktestPage authed={authed} showToast={showToast} />} />
          {authed && <Route path="/settings" element={<SettingsPage showToast={showToast} />} />}
          {authed && <Route path="/subscription" element={<SubscriptionPage showToast={showToast} />} />}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>

      <div id="toast-container" className="toast-container"></div>

      {showLogin && (
        <div className="modal-overlay" onClick={() => setShowLogin(false)}>
          <div className="modal-content" onClick={(e) => e.stopPropagation()}>
            <button
              className="modal-close"
              onClick={() => setShowLogin(false)}
            >
              ×
            </button>
            <Login onSuccess={handleLoginSuccess} />
          </div>
        </div>
      )}
    </div>
  );
}