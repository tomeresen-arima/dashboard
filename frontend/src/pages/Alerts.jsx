import React, { useState } from "react";
import { api } from "../api.js";
import { Card, Stat } from "../ui.jsx";

export default function AlertsPage({ showToast, addNotification }) {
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
    if (showToast) showToast("Alert created successfully", "success");
    if (addNotification) addNotification(`Alert created: ${alert.symbol} ${alert.condition} ${alert.value}`, "info");
  };

  const handleToggleAlert = (id) => {
    setAlerts(alerts.map(a => a.id === id ? { ...a, enabled: !a.enabled } : a));
  };

  const handleDeleteAlert = (id) => {
    setAlerts(alerts.filter(a => a.id !== id));
    if (showToast) showToast("Alert deleted", "info");
  };

  return (
    <div className="grid">
      <Card title="Create Custom Alert" wide>
        <div className="form-grid">
          <label>Alert Type
            <select value={newAlert.type} onChange={(e) => setNewAlert({ ...newAlert, type: e.target.value })}>
              <option value="price">Price Alert</option>
              <option value="volume">Volume Alert</option>
              <option value="regime">Regime Change</option>
              <option value="sentiment">Sentiment Alert</option>
            </select>
          </label>
          <label>Symbol
            <select value={newAlert.symbol} onChange={(e) => setNewAlert({ ...newAlert, symbol: e.target.value })}>
              <option value="BTC/USDT">BTC/USDT</option>
              <option value="ETH/USDT">ETH/USDT</option>
              <option value="SOL/USDT">SOL/USDT</option>
              <option value="BNB/USDT">BNB/USDT</option>
              <option value="XRP/USDT">XRP/USDT</option>
            </select>
          </label>
          <label>Condition
            <select value={newAlert.condition} onChange={(e) => setNewAlert({ ...newAlert, condition: e.target.value })}>
              <option value="above">Above</option>
              <option value="below">Below</option>
              <option value="crosses">Crosses</option>
            </select>
          </label>
          <label>Value
            <input
              type="number"
              value={newAlert.value}
              onChange={(e) => setNewAlert({ ...newAlert, value: e.target.value })}
              placeholder="Price threshold"
              step="any"
            />
          </label>
        </div>
        <button onClick={handleAddAlert}>Create Alert</button>
      </Card>

      <Card title="Active Alerts" wide>
        {alerts.length === 0 ? (
          <p className="empty">No alerts configured</p>
        ) : (
          <table className="table">
            <thead><tr><th>Type</th><th>Symbol</th><th>Condition</th><th>Value</th><th>Status</th><th>Actions</th></tr></thead>
            <tbody>
              {alerts.map((alert) => (
                <tr key={alert.id}>
                  <td><span className="pill">{alert.type}</span></td>
                  <td><strong>{alert.symbol}</strong></td>
                  <td>{alert.condition}</td>
                  <td>${alert.value.toLocaleString()}</td>
                  <td>
                    <span className={alert.enabled ? "up" : "muted"}>
                      {alert.enabled ? "Active" : "Paused"}
                    </span>
                  </td>
                  <td>
                    <button className="linklike" onClick={() => handleToggleAlert(alert.id)}>
                      {alert.enabled ? "Pause" : "Enable"}
                    </button>
                    <button className="linklike" onClick={() => handleDeleteAlert(alert.id)}>Delete</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>

      <Card title="Alert History" wide>
        <p className="muted">Recent triggered alerts will appear here</p>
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

      <Card title="Notification Settings" wide>
        <div className="form-grid">
          <label className="check">
            <input type="checkbox" defaultChecked />
            Enable browser notifications
          </label>
          <label className="check">
            <input type="checkbox" defaultChecked />
            Show toast notifications
          </label>
          <label className="check">
            <input type="checkbox" />
            Telegram alerts (configure in Settings)
          </label>
          <label className="check">
            <input type="checkbox" />
            Email alerts
          </label>
        </div>
      </Card>
    </div>
  );
}
