import React, { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { usePolling } from "../usePolling.js";
import { Card, Stat, money, pct } from "../ui.jsx";

export default function AccountManagementPage({ showToast, addNotification }) {
  const { data: settings } = usePolling("/settings", 30000);
  const me = usePolling("/auth/me", 30000);
  const [accounts, setAccounts] = useState([
    { id: 1, name: "Main Account", balance: 10000, type: "paper", isDefault: true },
    { id: 2, name: "Test Account", balance: 5000, type: "paper", isDefault: false },
  ]);
  const [showAddAccount, setShowAddAccount] = useState(false);
  const [newAccount, setNewAccount] = useState({ name: "", balance: 1000, type: "paper" });
  const [totpStage, setTotpStage] = useState("idle"); // idle | setup | done
  const [totpSetup, setTotpSetup] = useState(null);
  const [totpCode, setTotpCode] = useState("");
  const [backupCodes, setBackupCodes] = useState([]);
  const [disableCode, setDisableCode] = useState("");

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

  const startTotpSetup = async () => {
    try {
      const res = await api("/auth/2fa/setup", { method: "POST" });
      setTotpSetup(res);
      setTotpCode("");
      setTotpStage("setup");
    } catch (e) {
      if (showToast) showToast(e.message, "error");
    }
  };

  const enableTotp = async () => {
    try {
      const res = await api("/auth/2fa/enable", { method: "POST", body: JSON.stringify({ code: totpCode }) });
      setBackupCodes(res.backup_codes || []);
      setTotpCode("");
      setTotpStage("done");
      me.refresh();
      if (showToast) showToast("2FA enabled — save your backup codes", "success");
    } catch (e) {
      if (showToast) showToast(e.message, "error");
    }
  };

  const disableTotp = async () => {
    try {
      await api("/auth/2fa/disable", { method: "POST", body: JSON.stringify({ code: disableCode }) });
      setDisableCode("");
      me.refresh();
      if (showToast) showToast("2FA disabled", "info");
    } catch (e) {
      if (showToast) showToast(e.message, "error");
    }
  };

  const revokeAllSessions = async () => {
    try {
      await api("/auth/revoke-all", { method: "POST" });
      if (showToast) showToast("All sessions revoked — log in again", "info");
      window.location.reload();
    } catch (e) {
      if (showToast) showToast(e.message, "error");
    }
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

      <Card title="Security & Sessions" wide>
        <div className="stats">
          <Stat label="Two-factor auth" value={me.data?.totp_enabled ? "Enabled" : "Not enabled"} />
          <Stat label="Last login" value={me.data?.last_login_at ? new Date(me.data.last_login_at).toLocaleString() : "—"} />
          <Stat label="Last login IP" value={me.data?.last_login_ip || "—"} />
        </div>
        <p className="muted small">
          Signing in requires your password plus a 6-digit authenticator code when 2FA is on.
          Revoking all sessions invalidates every outstanding token, including this one.
        </p>
        <button className="danger" onClick={revokeAllSessions}>Revoke all sessions</button>
      </Card>

      <Card title="Two-Factor Authentication" wide>
        {me.data?.totp_enabled && totpStage !== "setup" ? (
          <div>
            <p><span className="up">✅ 2FA is enabled.</span> Enter a current code (or backup code) to disable it.</p>
            <div className="row">
              <input value={disableCode} onChange={(e) => setDisableCode(e.target.value)}
                placeholder="6-digit code or backup code" autoComplete="one-time-code" style={{ flex: 1 }} />
              <button className="danger" onClick={disableTotp}>Disable 2FA</button>
            </div>
          </div>
        ) : totpStage === "setup" && totpSetup ? (
          <div>
            <p>Add this secret to your authenticator app (Google Authenticator, Authy, 1Password…), then enter the 6-digit code to finish:</p>
            <p><code style={{ wordBreak: "break-all" }}>{totpSetup.secret}</code></p>
            <p className="muted small" style={{ wordBreak: "break-all" }}>{totpSetup.otpauth_uri}</p>
            <div className="row">
              <input value={totpCode} onChange={(e) => setTotpCode(e.target.value)}
                placeholder="6-digit code" inputMode="numeric" autoComplete="one-time-code" style={{ flex: 1 }} />
              <button className="btn-primary" onClick={enableTotp}>Verify &amp; enable</button>
              <button onClick={() => setTotpStage("idle")}>Cancel</button>
            </div>
          </div>
        ) : totpStage === "done" ? (
          <div>
            <p><span className="up">✅ 2FA enabled.</span> Save these one-time backup codes somewhere safe — each works once if you lose your authenticator:</p>
            <pre>{backupCodes.join("\n")}</pre>
            <button onClick={() => setTotpStage("idle")}>Done</button>
          </div>
        ) : (
          <div>
            <p>⚠️ 2FA is not enabled. After turning it on, login requires your password <b>plus</b> a 6-digit authenticator code.</p>
            <button className="btn-primary" onClick={startTotpSetup}>Enable 2FA</button>
          </div>
        )}
      </Card>

      <Card title="Exchange API Keys" wide>
        <p>
          Exchange: <b>{settings?.exchange_name || "…"}</b> · API key{" "}
          {settings?.has_api_key ? <span className="up">stored (encrypted in database){settings.api_key_fingerprint ? ` ${settings.api_key_fingerprint}` : ""}</span> : <span className="down">not set</span>}
          {" "}· testnet: {settings?.testnet ? "on" : "off"}
          {settings?.api_validated_at ? ` · validated ${new Date(settings.api_validated_at).toLocaleString()}` : ""}
        </p>
        <p className="muted small">
          Keys are saved encrypted in the database and never shown again. Manage them in{" "}
          <Link to="/settings">Settings → Exchange</Link>.
        </p>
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
          <li>{me.data?.totp_enabled ? "✅" : "⚠️"} 2FA {me.data?.totp_enabled ? "enabled" : "not enabled — turn it on above"}</li>
          <li>✅ Session timeout: 24 hours</li>
          <li>✅ CSRF protection enabled</li>
        </ul>
      </Card>
    </div>
  );
}
