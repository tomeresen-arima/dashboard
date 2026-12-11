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
    </div>
  );
}
