import React, { useState } from "react";
import { api } from "../api.js";
import { Card, Stat } from "../ui.jsx";
import { useT } from "../i18n/index.jsx";

export default function AlertsPage({ showToast, addNotification }) {
  const t = useT();
  const [alerts, setAlerts] = useState([
    { id: 1, type: "price", symbol: "BTC/USDT", condition: "above", value: 50000, enabled: true },
    { id: 2, type: "price", symbol: "ETH/USDT", condition: "below", value: 1500, enabled: false },
  ]);
  const [newAlert, setNewAlert] = useState({
    type: "price",
    symbol: "BTC/USDT",
    condition: "above",
    value: "",
  });

  const handleAddAlert = () => {
    if (!newAlert.value) return;
    const alert = {
      id: Date.now(),
      ...newAlert,
      value: Number(newAlert.value),
      enabled: true,
    };
    setAlerts([...alerts, alert]);
    setNewAlert({ type: "price", symbol: "BTC/USDT", condition: "above", value: "" });
    if (showToast) showToast(t("Alert created successfully"), "success");
    if (addNotification) addNotification(t("Alert created: {{symbol}} {{condition}} {{value}}", { symbol: alert.symbol, condition: alert.condition, value: alert.value }), "info");
  };

  const handleToggleAlert = (id) => {
    setAlerts(alerts.map(a => a.id === id ? { ...a, enabled: !a.enabled } : a));
  };

  const handleDeleteAlert = (id) => {
    setAlerts(alerts.filter(a => a.id !== id));
    if (showToast) showToast(t("Alert deleted"), "info");
  };

  return (
    <div className="grid">
      <Card title={t("Create Custom Alert")} wide>
        <div className="form-grid">
          <label>{t("Alert Type")}
            <select value={newAlert.type} onChange={(e) => setNewAlert({ ...newAlert, type: e.target.value })}>
              <option value="price">{t("Price Alert")}</option>
              <option value="volume">{t("Volume Alert")}</option>
              <option value="regime">{t("Regime Change")}</option>
              <option value="sentiment">{t("Sentiment Alert")}</option>
            </select>
          </label>
          <label>{t("Symbol")}
            <select value={newAlert.symbol} onChange={(e) => setNewAlert({ ...newAlert, symbol: e.target.value })}>
              <option value="BTC/USDT">BTC/USDT</option>
              <option value="ETH/USDT">ETH/USDT</option>
              <option value="SOL/USDT">SOL/USDT</option>
              <option value="BNB/USDT">BNB/USDT</option>
              <option value="XRP/USDT">XRP/USDT</option>
            </select>
          </label>
          <label>{t("Condition")}
            <select value={newAlert.condition} onChange={(e) => setNewAlert({ ...newAlert, condition: e.target.value })}>
              <option value="above">{t("Above")}</option>
              <option value="below">{t("Below")}</option>
              <option value="crosses">{t("Crosses")}</option>
            </select>
          </label>
          <label>{t("Value")}
            <input
              type="number"
              value={newAlert.value}
              onChange={(e) => setNewAlert({ ...newAlert, value: e.target.value })}
              placeholder={t("Price threshold")}
              step="any"
            />
          </label>
        </div>
        <button onClick={handleAddAlert}>{t("Create Alert")}</button>
      </Card>

      <Card title={t("Active Alerts")} wide>
        {alerts.length === 0 ? (
          <p className="empty">{t("No alerts configured")}</p>
        ) : (
          <table className="table">
            <thead><tr><th>{t("Type")}</th><th>{t("Symbol")}</th><th>{t("Condition")}</th><th>{t("Value")}</th><th>{t("Status")}</th><th>{t("Actions")}</th></tr></thead>
            <tbody>
              {alerts.map((alert) => (
                <tr key={alert.id}>
                  <td><span className="pill">{t(alert.type.charAt(0).toUpperCase() + alert.type.slice(1))}</span></td>
                  <td><strong>{alert.symbol}</strong></td>
                  <td>{t(alert.condition.charAt(0).toUpperCase() + alert.condition.slice(1))}</td>
                  <td>${alert.value.toLocaleString()}</td>
                  <td>
                    <span className={alert.enabled ? "up" : "muted"}>
                      {alert.enabled ? t("Active") : t("Paused")}
                    </span>
                  </td>
                  <td>
                    <button className="linklike" onClick={() => handleToggleAlert(alert.id)}>
                      {alert.enabled ? t("Pause") : t("Enable")}
                    </button>
                    <button className="linklike" onClick={() => handleDeleteAlert(alert.id)}>{t("Delete")}</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>

      <Card title={t("Alert History")} wide>
        <p className="muted">{t("Recent triggered alerts will appear here")}</p>
        <div className="cards">
          <article className="mini">
            <h3>🔔 BTC/USDT crossed $50,000</h3>
            <p className="muted small">2 hours ago</p>
          </article>
          <article className="mini">
            <h3>📊 Market regime changed to bullish</h3>
            <p className="muted small">5 hours ago</p>
          </article>
        </div>
      </Card>

      <Card title={t("Notification Settings")} wide>
        <div className="form-grid">
          <label className="check">
            <input type="checkbox" defaultChecked />
            {t("Enable browser notifications")}
          </label>
          <label className="check">
            <input type="checkbox" defaultChecked />
            {t("Show toast notifications")}
          </label>
          <label className="check">
            <input type="checkbox" />
            {t("Telegram alerts (configure in Settings)")}
          </label>
          <label className="check">
            <input type="checkbox" />
            {t("Email alerts")}
          </label>
        </div>
      </Card>
    </div>
  );
}
