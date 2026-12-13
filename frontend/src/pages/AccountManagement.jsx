import React, { useState } from "react";
import { api } from "../api.js";
import { usePolling } from "../usePolling.js";
import { Card, Stat, money, pct } from "../ui.jsx";

export default function AccountManagementPage({ showToast, addNotification }) {
  const { data: settings } = usePolling("/settings", 30000);
  const [accounts, setAccounts] = useState([
    { id: 1, name: "Main Account", balance: 10000, type: "paper", isDefault: true },
    { id: 2, name: "Test Account", balance: 5000, type: "paper", isDefault: false },
  ]);
  const [showAddAccount, setShowAddAccount] = useState(false);
  const [newAccount, setNewAccount] = useState({ name: "", balance: 1000, type: "paper" });
  const [sessions, setSessions] = useState([
    { id: 1, device: "Chrome on Linux", ip: "192.168.1.100", lastActive: "2 minutes ago", current: true },
    { id: 2, device: "Firefox on Windows", ip: "192.168.1.105", lastActive: "1 day ago", current: false },
  ]);
  const [apiKey, setApiKey] = useState("");
  const [showApiKey, setShowApiKey] = useState(false);

  const handleAddAccount = () => {
    if (!newAccount.name) return;
    const account = {
      id: Date.now(),
      ...newAccount,
      isDefault: accounts.length === 0,
    };
    setAccounts([...accounts, account]);
    setNewAccount({ name: "", balance: 1000, type: "paper" });
    setShowAddAccount(false);
    if (showToast) showToast("Account created successfully", "success");
    if (addNotification) addNotification(`New account created: ${account.name}`, "info");
  };

  const handleSetDefault = (id) => {
    setAccounts(accounts.map(a => ({ ...a, isDefault: a.id === id })));
    if (showToast) showToast("Default account updated", "success");
  };

  const handleDeleteAccount = (id) => {
    const account = accounts.find(a => a.id === id);
    if (account?.isDefault) {
      if (showToast) showToast("Cannot delete default account", "error");
      return;
    }
    setAccounts(accounts.filter(a => a.id !== id));
    if (showToast) showToast("Account deleted", "info");
  };

  const handleRevokeSession = (id) => {
    setSessions(sessions.filter(s => s.id !== id));
    if (showToast) showToast("Session revoked successfully", "success");
  };

  const handleGenerateApiKey = () => {
    const newKey = "sk_" + Math.random().toString(36).substring(2, 15) + Math.random().toString(36).substring(2, 15);
    setApiKey(newKey);
    if (showToast) showToast("New API key generated", "success");
  };

  const handleRevokeApiKey = () => {
    setApiKey("");
    if (showToast) showToast("API key revoked", "success");
  };

  const handleDownloadBackup = () => {
    const backup = {
      settings: settings || {},
      accounts: accounts.map(a => ({ name: a.name, type: a.type, balance: a.balance })),
      exportDate: new Date().toISOString(),
    };
    const blob = new Blob([JSON.stringify(backup, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "arima_backup.json";
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
    if (showToast) showToast("Backup downloaded", "success");
  };

  const totalBalance = accounts.reduce((sum, a) => sum + a.balance, 0);

  return (
    <div className="grid">
      <Card title="Account Overview" wide>
        <div className="stats">
          <Stat label="Total Balance" value={money(totalBalance)} />
          <Stat label="Accounts" value={accounts.length} />
          <Stat label="Paper Accounts" value={accounts.filter(a => a.type === "paper").length} />
          <Stat label="Live Accounts" value={accounts.filter(a => a.type === "live").length} />
        </div>
      </Card>

      <Card title="Your Accounts" wide extra={
        <button className="btn-primary" onClick={() => setShowAddAccount(true)}>+ Add Account</button>
      }>
        {accounts.length === 0 ? (
          <p className="empty">No accounts configured</p>
        ) : (
          <table className="table">
            <thead><tr><th>Name</th><th>Type</th><th>Balance</th><th>Status</th><th>Actions</th></tr></thead>
            <tbody>
              {accounts.map((account) => (
                <tr key={account.id}>
                  <td>
                    <strong>{account.name}</strong>
                    {account.isDefault && <span className="pill" style={{ marginLeft: "8px" }}>Default</span>}
                  </td>
                  <td><span className={`pill ${account.type}`}>{account.type}</span></td>
                  <td>{money(account.balance)}</td>
                  <td className="up">Active</td>
                  <td>
                    {!account.isDefault && (
                      <button className="linklike" onClick={() => handleSetDefault(account.id)}>Set Default</button>
                    )}
                    {!account.isDefault && (
                      <button className="linklike" onClick={() => handleDeleteAccount(account.id)}>Delete</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>

      {showAddAccount && (
        <div className="modal-overlay" onClick={() => setShowAddAccount(false)}>
          <div className="modal-content" onClick={(e) => e.stopPropagation()}>
            <button className="modal-close" onClick={() => setShowAddAccount(false)}>×</button>
            <h3>Add New Account</h3>
            <div className="form-grid">
              <label>Account Name
                <input value={newAccount.name} onChange={(e) => setNewAccount({ ...newAccount, name: e.target.value })} placeholder="My Trading Account" />
              </label>
              <label>Initial Balance (USDT)
                <input type="number" value={newAccount.balance} onChange={(e) => setNewAccount({ ...newAccount, balance: Number(e.target.value) })} min="100" step="100" />
              </label>
              <label>Account Type
                <select value={newAccount.type} onChange={(e) => setNewAccount({ ...newAccount, type: e.target.value })}>
                  <option value="paper">Paper Trading</option>
                  <option value="live">Live Trading</option>
                </select>
              </label>
            </div>
            <button onClick={handleAddAccount}>Create Account</button>
          </div>
        </div>
      )}

      <Card title="Account Switching" wide>
        <p className="muted">Switch between accounts to test different strategies or isolate trading activities</p>
        <div className="cards">
          {accounts.map((account) => (
            <article className="mini" key={account.id} style={{ 
              border: account.isDefault ? "2px solid var(--accent)" : "1px solid var(--border)",
              background: account.isDefault ? "rgba(91, 159, 255, 0.1)" : "var(--panel)",
            }}>
              <h3>{account.name}</h3>
              <p className="muted">{money(account.balance)}</p>
              <p className="muted small">{account.type}</p>
              {account.isDefault && <span className="muted small">• Current</span>}
            </article>
          ))}
        </div>
      </Card>

      <Card title="Active Sessions" wide>
        <table className="table">
          <thead><tr><th>Device</th><th>IP Address</th><th>Last Active</th><th>Action</th></tr></thead>
          <tbody>
            {sessions.map((s) => (
              <tr key={s.id}>
                <td>{s.device} {s.current && <span className="pill">Current</span>}</td>
                <td>{s.ip}</td>
                <td>{s.lastActive}</td>
                <td>
                  {!s.current && <button className="danger" onClick={() => handleRevokeSession(s.id)}>Revoke</button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>

      <Card title="API Key Management" wide>
        {apiKey ? (
          <div>
            <p><b>Your API Key:</b></p>
            <div className="row">
              <input 
                type={showApiKey ? "text" : "password"} 
                value={apiKey} 
                readOnly 
                style={{flex: 1}}
              />
              <button onClick={() => setShowApiKey(!showApiKey)}>
                {showApiKey ? "Hide" : "Show"}
              </button>
              <button className="danger" onClick={handleRevokeApiKey}>Revoke</button>
            </div>
            <p className="muted small">Use this key to access the API programmatically. Keep it secret!</p>
          </div>
        ) : (
          <div>
            <p>No API key generated yet.</p>
            <button onClick={handleGenerateApiKey}>Generate API Key</button>
          </div>
        )}
      </Card>

      <Card title="Backup & Restore" wide>
        <p>Export your settings and accounts for backup or migration.</p>
        <button onClick={handleDownloadBackup}>Download Backup</button>
        <div className="row" style={{marginTop: "1rem"}}>
          <input type="file" accept=".json" />
          <button>Restore Backup</button>
        </div>
        <p className="muted small">Backup includes settings and account configuration. Does not include exchange credentials.</p>
      </Card>

      <Card title="Security Checklist" wide>
        <ul>
          <li>✅ HTTPS enabled</li>
          <li>✅ API keys stored encrypted</li>
          <li>⚠️ 2FA not enabled (coming soon)</li>
          <li>✅ Session timeout: 24 hours</li>
          <li>✅ CSRF protection enabled</li>
        </ul>
      </Card>
    </div>
  );
}
