import React, { useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { usePolling } from "../usePolling.js";
import { COINS, Card, Confirm, coin, money, px, tone, when } from "../ui.jsx";
import { useT } from "../i18n/index.jsx";

const LIMIT = 20;

export default function TradesPage({ authed, showToast }) {
  const t = useT();
  const [offset, setOffset] = useState(0);
  const [filter, setFilter] = useState("");
  const [searchTerm, setSearchTerm] = useState("");
  const [symbolFilter, setSymbolFilter] = useState("all");
  const [form, setForm] = useState({ symbol: "BTC/USDT", side: "buy", usdt: "25", stop_pct: "5", take_pct: "", asset_class: "crypto", leverage: "5" });
  const [pending, setPending] = useState(null);
  const [msg, setMsg] = useState({ text: "", type: "" });
  const { data: page, error, refresh } = usePolling(
    authed ? `/trades?limit=${LIMIT}&offset=${offset}${filter ? `&status=${filter}` : ""}` : null, 6000);
  const { data: prices } = usePolling("/market/prices", 6000);
  const { data: settings } = usePolling(authed ? "/settings" : null, 30000);
  const price = prices?.find((p) => p.symbol === form.symbol)?.price;
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });
  const live = settings?.live_trading;
  const total = page?.total ?? 0;

  // Prefill the USDT size from the preferred crypto quantity (once).
  const prefilled = useRef(false);
  useEffect(() => {
    if (!prefilled.current && settings?.default_amount_crypto && price) {
      prefilled.current = true;
      const usdt = settings.default_amount_crypto * price;
      setForm((f) => ({ ...f, usdt: String(Math.round(usdt * 100) / 100) }));
    }
  }, [settings, price]);

  // Filter trades by search term and symbol
  const filteredTrades = page?.trades?.filter((t) => {
    const matchesSearch = !searchTerm || 
      t.symbol.toLowerCase().includes(searchTerm.toLowerCase()) ||
      t.bot.toLowerCase().includes(searchTerm.toLowerCase());
    const matchesSymbol = symbolFilter === "all" || t.symbol === symbolFilter;
    return matchesSearch && matchesSymbol;
  }) || [];

  async function confirm() {
    const p = pending;
    setPending(null);
    try {
      if (p.close) await api(`/trades/${p.close}/close`, { method: "POST" });
      else await api("/trades", { method: "POST", body: JSON.stringify(p.order) });
      setMsg({ text: p.close ? t("Position closed.") : t("Order placed."), type: "success" });
      if (showToast) showToast(p.close ? t("Position closed successfully") : t("Order placed successfully"), "success", t("Success"));
    } catch (e) {
      setMsg({ text: e.message, type: "error" });
      if (showToast) showToast(e.message, "error", t("Error"));
    }
    refresh();
  }

  function submit(e) {
    e.preventDefault();
    const usdt = Number(form.usdt);
    if (!price || !(usdt > 0)) return setMsg({ text: t("Enter an amount and wait for a price."), type: "error" });
    const order = { symbol: form.symbol, side: live ? "buy" : form.side, amount: usdt / price };
    if (form.stop_pct) order.stop_pct = Number(form.stop_pct);
    if (form.take_pct) order.take_pct = Number(form.take_pct);
    if (form.asset_class === "futures") {
      order.asset_class = "futures";
      order.leverage = Number(form.leverage) || 1;
    }
    const modeTxt = live ? t("with REAL money") : t("simulated");
    const futTxt = form.asset_class === "futures" ? t(", {{leverage}}x futures (paper)", { leverage: order.leverage }) : "";
    setPending({ order, text: t("{{side}} about ${{usdt}} of {{symbol}} at {{price}}, {{mode}}{{fut}}?", { side: order.side.toUpperCase(), usdt, symbol: coin(form.symbol), price: px(price), mode: modeTxt, fut: futTxt }) });
  }

  return (
    <div className="grid">
      {!authed && (
        <Card title={t("Login required")} wide>
          <p className="empty">{t("Please login to place orders and view your trades.")}</p>
        </Card>
      )}

      {authed && (
        <>
          <Card title={t("Manual order")} wide>
            <form className="inline-form" onSubmit={submit}>
              <label>{t("Coin")}
                <select value={form.symbol} onChange={set("symbol")}>{COINS.map((s) => <option key={s} value={s}>{coin(s)}</option>)}</select>
              </label>
              <label>{t("Side")}
                <select value={live ? "buy" : form.side} onChange={set("side")}>
                  <option value="buy">{t("Buy")}</option>
                  {!live && <option value="sell">{t("Short (paper only)")}</option>}
                </select>
              </label>
              <label>{t("Market")}
                <select value={form.asset_class} onChange={(e) => {
                  const v = e.target.value;
                  setForm({ ...form, asset_class: v, leverage: v === "futures" ? String(settings?.leverage || 5) : form.leverage });
                }}>
                  <option value="crypto">{t("Crypto spot")}</option>
                  <option value="futures">{t("Futures (paper)")}</option>
                </select>
              </label>
              {form.asset_class === "futures" && (
                <label>{t("Leverage (x)")}<input type="number" min="1" max="125" step="1" value={form.leverage} onChange={set("leverage")} /></label>
              )}
              <label>{t("Size (USDT)")}<input type="number" min="1" step="any" value={form.usdt} onChange={set("usdt")} /></label>
              <label>{t("Stop loss %")}<input type="number" min="0.1" max="90" step="any" value={form.stop_pct} onChange={set("stop_pct")} placeholder={t("none")} /></label>
              <label>{t("Take profit %")}<input type="number" min="0.1" max="90" step="any" value={form.take_pct} onChange={set("take_pct")} placeholder={t("none")} /></label>
              <button>{t("Place order")}</button>
            </form>
            {msg.text && <p className={msg.type} role="status">{msg.text}</p>}
          </Card>

          <Card title={t("Trades ({{shown}} of {{total}})", { shown: filteredTrades.length, total })} wide extra={
            <div className="row">
              <input
                type="text"
                placeholder={t("Search...")}
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                style={{ padding: "4px 8px", borderRadius: "4px", border: "1px solid var(--border)", background: "var(--panel2)", color: "var(--text)" }}
              />
              <select aria-label={t("Filter")} value={filter} onChange={(e) => { setFilter(e.target.value); setOffset(0); }}>
                <option value="">{t("All")}</option><option value="open">{t("Open")}</option><option value="closed">{t("Closed")}</option>
              </select>
              <select aria-label={t("Symbol")} value={symbolFilter} onChange={(e) => setSymbolFilter(e.target.value)}>
                <option value="all">{t("All Symbols")}</option>
                <option value="BTC/USDT">BTC</option>
                <option value="ETH/USDT">ETH</option>
                <option value="SOL/USDT">SOL</option>
                <option value="BNB/USDT">BNB</option>
                <option value="XRP/USDT">XRP</option>
                <option value="DOGE/USDT">DOGE</option>
              </select>
              <a href="/api/trades/export" download>{t("Export CSV")}</a>
            </div>
          }>
            {error && <p className="error">{error}</p>}
            {filteredTrades.length ? (
              <>
                <div className="scroll">
                  <table className="table">
                    <thead><tr><th>{t("Opened")}</th><th>{t("Source")}</th><th>{t("Coin")}</th><th>{t("Side")}</th><th>{t("Value")}</th><th>{t("Entry")}</th><th>{t("Exit")}</th><th>{t("Why")}</th><th>{t("Mode")}</th><th>PnL</th><th></th></tr></thead>
                    <tbody>
                      {filteredTrades.map((tr) => (
                        <tr key={tr.id}>
                          <td>{when(tr.created_at)}</td><td>{tr.bot}</td><td><b>{coin(tr.symbol)}</b></td>
                          <td><span className={`pill ${tr.side}`}>{tr.side}</span></td>
                          <td>{money(tr.amount * tr.price)}</td><td>{px(tr.price)}</td><td>{px(tr.exit_price)}</td>
                          <td>{tr.exit_reason || tr.status}</td><td>{tr.mode}</td>
                          <td className={tone(tr.pnl)}>{tr.status === "closed" ? money(tr.pnl, true) : "—"}</td>
                          <td>{tr.status === "open" && <button className="linklike" onClick={() => setPending({ close: tr.id, text: t("Close {{symbol}} position #{{id}}?", { symbol: coin(tr.symbol), id: tr.id }) })}>{t("Close")}</button>}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <div className="pagination">
                  <button className="linklike" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - LIMIT))}>{t("Previous")}</button>
                  <span className="muted small">{offset + 1}–{Math.min(offset + LIMIT, total)} {t("of")} {total}</span>
                  <button className="linklike" disabled={offset + LIMIT >= total} onClick={() => setOffset(offset + LIMIT)}>{t("Next")}</button>
                </div>
              </>
            ) : <p className="empty">{searchTerm || symbolFilter !== "all" ? t("No trades match your filters.") : t("No trades here yet.")}</p>}
          </Card>

          {pending && <Confirm title={t("Please confirm")} danger={live} onNo={() => setPending(null)} onYes={confirm}>{pending.text}</Confirm>}
        </>
      )}
    </div>
  );
}
