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
import MLMetricsPage from "./pages/MLMetrics.jsx";
import MarketChartsPage from "./pages/MarketCharts.jsx";
import RiskCalculatorPage from "./pages/RiskCalculator.jsx";
import AlertsPage from "./pages/Alerts.jsx";
import StrategyComparisonPage from "./pages/StrategyComparison.jsx";
import FeatureImportancePage from "./pages/FeatureImportance.jsx";
import AccountManagementPage from "./pages/AccountManagement.jsx";
import ScreenersPage from "./pages/Screeners.jsx";
import AnalyticsPage from "./pages/Analytics.jsx";
import AdminPage from "./pages/Admin.jsx";
import { TickerBanner } from "./ui.jsx";
import { useT, useLang, LANG_NAMES } from "./i18n/index.jsx";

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

function Nav({ authed, me, onLoginClick, onLogout, onSubscriptionClick, theme, toggleTheme, notificationCount, onNotificationClick }) {
  const navigate = useNavigate();
  const t = useT();
  const { lang, setLang, langs } = useLang();
  return (
    <nav className="nav">
      <div className="brand">Arima&nbsp;Trading</div>
      <div className="links">
        <NavLink to="/" end>
          {t("Dashboard")}
        </NavLink>
        <NavLink to="/bots">{t("Bots")}</NavLink>
        <NavLink to="/trades">{t("Trades")}</NavLink>
        <NavLink to="/stocks">{t("Stocks")}</NavLink>
        <NavLink to="/screeners">{t("Screeners")}</NavLink>
        <NavLink to="/charts">{t("Charts")}</NavLink>
        <NavLink to="/analytics">{t("Analytics")}</NavLink>
        <NavLink to="/risk">{t("Risk Calc")}</NavLink>
        <NavLink to="/alerts">{t("Alerts")}</NavLink>
        <NavLink to="/comparison">{t("Compare")}</NavLink>
        <NavLink to="/features">{t("Features")}</NavLink>
        {authed && <NavLink to="/accounts">{t("Accounts")}</NavLink>}
        <NavLink to="/backtest">{t("Backtest")}</NavLink>
        {authed && <NavLink to="/ml-metrics">{t("ML Metrics")}</NavLink>}
        <NavLink to="/subscription" onClick={onSubscriptionClick}>{t("Subscription")}</NavLink>
        {authed && <NavLink to="/settings">{t("Settings")}</NavLink>}
        {me?.is_admin && <NavLink to="/admin">{t("Admin")}</NavLink>}
        {authed && (
          <button className="linklike" onClick={onNotificationClick} style={{ position: "relative" }}>
            🔔
            {notificationCount > 0 && (
              <span style={{
                position: "absolute",
                top: "-4px",
                right: "-4px",
                background: "var(--down)",
                color: "white",
                borderRadius: "50%",
                width: "16px",
                height: "16px",
                fontSize: "10px",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
              }}>
                {notificationCount > 9 ? "9+" : notificationCount}
              </span>
            )}
          </button>
        )}
        <select
          className="linklike"
          value={lang}
          onChange={(e) => setLang(e.target.value)}
          title={t("Language")}
          style={{ background: "none", border: "none", color: "var(--muted)", cursor: "pointer", font: "inherit" }}
        >
          {langs.map((l) => (
            <option key={l} value={l}>{LANG_NAMES[l]}</option>
          ))}
        </select>
        <button className="linklike" onClick={toggleTheme} title={t("Toggle theme")}>
          {theme === "dark" ? "☀️" : "🌙"}
        </button>
        {authed ? (
          <>
            <span className="muted small">{me?.email}</span>
            <button className="linklike" onClick={onLogout}>
              {t("Logout")}
            </button>
          </>
        ) : (
          <button className="btn-primary" onClick={onLoginClick}>
            {t("Login")}
          </button>
        )}
      </div>
    </nav>
  );
}

export default function App() {
  const t = useT();
  const [authed, setAuthed] = useState(false);
  const [ready, setReady] = useState(false);
  const [me, setMe] = useState(null);
  const [showLogin, setShowLogin] = useState(false);
  const [loginRedirect, setLoginRedirect] = useState(null);
  const [tickerItems, setTickerItems] = useState([]);
  const [theme, setTheme] = useState("dark");
  const [notifications, setNotifications] = useState([]);
  const [showNotifications, setShowNotifications] = useState(false);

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
    // Load saved theme
    const savedTheme = localStorage.getItem("theme") || "dark";
    setTheme(savedTheme);
    document.documentElement.setAttribute("data-theme", savedTheme);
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

  const toggleTheme = () => {
    const newTheme = theme === "dark" ? "light" : "dark";
    setTheme(newTheme);
    localStorage.setItem("theme", newTheme);
    document.documentElement.setAttribute("data-theme", newTheme);
  };

  const handleLoginSuccess = () => {
    setAuthed(true);
    setShowLogin(false);
    checkAuth();
    showToast(t("Successfully logged in!"), "success", t("Welcome back"));
    if (loginRedirect) {
      setLoginRedirect(null);
    }
  };

  const handleLogout = async () => {
    try {
      await api("/auth/logout", { method: "POST" });
    } catch (_) {}
    setAuthed(false);
    setMe(null);
    showToast(t("Logged out successfully"), "info");
  };

  const handleSubscriptionClick = () => {
    if (!authed) {
      setLoginRedirect("/subscription");
      setShowLogin(true);
    }
  };

  const addNotification = (message, type = "info") => {
    const notification = {
      id: Date.now(),
      message,
      type,
      timestamp: new Date(),
      read: false,
    };
    setNotifications((prev) => [notification, ...prev].slice(0, 50));
  };

  const markAsRead = (id) => {
    setNotifications((prev) =>
      prev.map((n) => (n.id === id ? { ...n, read: true } : n))
    );
  };

  const clearNotifications = () => {
    setNotifications([]);
  };

  const unreadCount = notifications.filter((n) => !n.read).length;

  if (!ready) return <div className="container muted">{t("Loading…")}</div>;

  return (
    <div className="app">
      <Nav
        authed={authed}
        me={me}
        onLoginClick={() => setShowLogin(true)}
        onLogout={handleLogout}
        onSubscriptionClick={handleSubscriptionClick}
        theme={theme}
        toggleTheme={toggleTheme}
        notificationCount={unreadCount}
        onNotificationClick={() => setShowNotifications(!showNotifications)}
      />
      <TickerBanner items={tickerItems} speed={45} />
      {authed && (
        <header className="topbar">
          <div className="who">
            {me ? `${me.email} ${me.is_pro ? `· ${t("PRO")}` : `· ${t("Free")}`}` : ""}
          </div>
        </header>
      )}
      <main className="container">
        <Routes>
          <Route path="/" element={<Dashboard authed={authed} showToast={showToast} addNotification={addNotification} />} />
          <Route path="/bots" element={<BotsPage authed={authed} showToast={showToast} addNotification={addNotification} />} />
          <Route path="/trades" element={<TradesPage authed={authed} showToast={showToast} addNotification={addNotification} />} />
          <Route path="/stocks" element={<StocksPage authed={authed} showToast={showToast} addNotification={addNotification} />} />
          <Route path="/screeners" element={<ScreenersPage authed={authed} showToast={showToast} />} />
          <Route path="/charts" element={<MarketChartsPage authed={authed} showToast={showToast} addNotification={addNotification} />} />
          <Route path="/analytics" element={<AnalyticsPage authed={authed} />} />
          <Route path="/risk" element={<RiskCalculatorPage authed={authed} showToast={showToast} addNotification={addNotification} />} />
          <Route path="/alerts" element={<AlertsPage authed={authed} showToast={showToast} addNotification={addNotification} />} />
          <Route path="/comparison" element={<StrategyComparisonPage authed={authed} showToast={showToast} addNotification={addNotification} />} />
          <Route path="/features" element={<FeatureImportancePage authed={authed} showToast={showToast} addNotification={addNotification} />} />
          {authed && <Route path="/accounts" element={<AccountManagementPage authed={authed} showToast={showToast} addNotification={addNotification} />} />}
          <Route path="/backtest" element={<BacktestPage authed={authed} showToast={showToast} addNotification={addNotification} />} />
          <Route path="/subscription" element={<SubscriptionPage authed={authed} showToast={showToast} onLoginClick={() => { setLoginRedirect("/subscription"); setShowLogin(true); }} />} />
          {authed && <Route path="/settings" element={<SettingsPage showToast={showToast} addNotification={addNotification} />} />}
          {authed && <Route path="/ml-metrics" element={<MLMetricsPage showToast={showToast} addNotification={addNotification} />} />}
          {me?.is_admin && <Route path="/admin" element={<AdminPage showToast={showToast} />} />}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>

      <div id="toast-container" className="toast-container"></div>

      {showNotifications && (
        <div className="notification-panel">
          <div className="notification-header">
            <h3>{t("Notifications")}</h3>
            <button className="linklike" onClick={clearNotifications}>{t("Clear all")}</button>
            <button className="modal-close" onClick={() => setShowNotifications(false)}>×</button>
          </div>
          <div className="notification-list">
            {notifications.length === 0 ? (
              <p className="empty">{t("No notifications")}</p>
            ) : (
              notifications.map((n) => (
                <div
                  key={n.id}
                  className={`notification-item ${n.read ? "read" : "unread"}`}
                  onClick={() => markAsRead(n.id)}
                >
                  <span className={`notification-type ${n.type}`}>
                    {n.type === "success" ? "✓" : n.type === "error" ? "✕" : "ℹ"}
                  </span>
                  <span className="notification-message">{n.message}</span>
                  <span className="notification-time">
                    {new Date(n.timestamp).toLocaleTimeString()}
                  </span>
                </div>
              ))
            )}
          </div>
        </div>
      )}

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