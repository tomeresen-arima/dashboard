import React, { useState } from "react";
import { api } from "../api.js";
import { usePolling } from "../usePolling.js";
import { Card, Stat } from "../ui.jsx";
import { useT } from "../i18n/index.jsx";

export default function AdminPage({ showToast }) {
  const t = useT();
  const { data: overview, refresh: reloadOverview } = usePolling("/admin/overview", 30000);
  const { data: users, refresh: reloadUsers } = usePolling("/admin/users", 15000);
  const [busy, setBusy] = useState(null);

  const act = async (uid, action, body) => {
    setBusy(`${uid}:${action}`);
    try {
      await api(`/admin/users/${uid}/${action}`, { method: "POST", body: body ? JSON.stringify(body) : undefined });
      if (showToast) showToast(t("Done"), "success");
      reloadUsers(); reloadOverview();
    } catch (e) {
      if (showToast) showToast(e.message, "error");
    } finally {
      setBusy(null);
    }
  };

  const st = (u) => u.settings || {};
  const trades = u => {
    const o = u.trades?.open?.count || 0, c = u.trades?.closed?.count || 0;
    return `${o} open / ${c} closed`;
  };

  return (
    <div>
      <h1>{t("Admin")}</h1>
      <div className="stats-grid" style={{ marginBottom: 16 }}>
        <Stat label={t("Users")} value={overview?.users ?? "—"} />
        <Stat label={t("Pro users")} value={overview?.pro ?? "—"} />
        <Stat label={t("Open trades")} value={overview?.open_trades ?? "—"} />
      </div>
      <Card title={t("Users")}>
        <table className="table">
          <thead>
            <tr>
              <th>{t("User")}</th><th>{t("Pro")}</th><th>{t("Bot")}</th>
              <th>{t("Mode")}</th><th>{t("Exchange")}</th><th>{t("Trades")}</th>
              <th>{t("Last login")}</th><th>{t("Actions")}</th>
            </tr>
          </thead>
          <tbody>
            {(users || []).map((u) => {
              const s = st(u);
              const mode = s.live_trading ? "LIVE" : s.auto_trade ? "auto" : "manual";
              const botOff = s.bot_enabled === false;
              return (
                <tr key={u.id}>
                  <td>
                    <div>{u.email}</div>
                    <div className="muted small">
                      {u.is_admin ? "admin · " : ""}{u.totp_enabled ? "2FA · " : ""}
                      {s.has_api_key ? t("key set") : t("no key")}
                    </div>
                    {(u.flags || []).length > 0 && (
                      <div style={{ display: "flex", gap: 4, flexWrap: "wrap", marginTop: 4 }}>
                        {(u.flags || []).map((f) => (
                          <span key={f} className={`badge ${f === "live" ? "bearish" : "neutral"}`}
                            style={{ fontSize: 10, padding: "1px 6px" }}>{t(f)}</span>
                        ))}
                      </div>
                    )}
                  </td>
                  <td>
                    <span className={`badge ${u.is_pro ? "bullish" : "neutral"}`}>
                      {u.is_pro ? "Pro" : "Free"}
                    </span>
                  </td>
                  <td>{s.bot || "—"}{s.bot_enabled === false ? ` (${t("off")})` : ""}</td>
                  <td>
                    <span className={`badge ${mode === "LIVE" ? "bearish" : "neutral"}`}>{mode}</span>
                    {s.asset === "futures" ? ` · ${s.leverage}x` : ""}
                  </td>
                  <td>{s.exchange || "—"}{s.testnet ? ` (${t("testnet")})` : ""}</td>
                  <td className="small">{trades(u)}</td>
                  <td className="small muted">{u.last_login_at ? new Date(u.last_login_at).toLocaleString() : "—"}</td>
                  <td>
                    <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                      {!u.is_pro && u.id !== undefined && (
                        <button className="btn small" disabled={busy === `${u.id}:pro`}
                          onClick={() => act(u.id, "pro", { is_pro: true })}>{t("Grant Pro")}</button>
                      )}
                      {u.is_pro && (
                        <button className="btn small" disabled={busy === `${u.id}:pro`}
                          onClick={() => act(u.id, "pro", { is_pro: false })}>{t("Revoke Pro")}</button>
                      )}
                      <button className="btn small" disabled={busy === `${u.id}:reset-settings`}
                        onClick={() => { if (confirm(t("Reset trading settings to defaults? Credentials are kept."))) act(u.id, "reset-settings"); }}>
                        {t("Reset")}
                      </button>
                      {botOff ? (
                        <button className="btn small" disabled={busy === `${u.id}:enable`}
                          onClick={() => act(u.id, "enable")}>{t("Enable")}</button>
                      ) : (
                        <button className="btn small" disabled={busy === `${u.id}:disable` || u.is_admin}
                          onClick={() => { if (confirm(t("Disable this user? Sessions revoked, trading stopped."))) act(u.id, "disable"); }}>
                          {t("Disable")}
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              );
            })}
            {users && users.length === 0 && (
              <tr><td colSpan={8} className="muted">{t("No users")}</td></tr>
            )}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
