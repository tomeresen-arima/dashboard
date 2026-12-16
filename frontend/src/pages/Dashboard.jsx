import React, { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { usePolling } from "../usePolling.js";
import { Card, Confirm, LineChart, ShareButtons, Stat, PieChart, coin, money, pct, px, tone, when } from "../ui.jsx";
import { useT } from "../i18n/index.jsx";

function Globe() {
  const dots = [];
  const N = 160;
  const R = 140;
  const golden = Math.PI * (3 - Math.sqrt(5));
  for (let i = 0; i < N; i++) {
    const y = 1 - (i / (N - 1)) * 2;
    const r = Math.sqrt(Math.max(0, 1 - y * y));
    const theta = golden * i;
    dots.push(
      <span
        key={i}
        className="globe-dot"
        style={{
          "--x": `${(Math.cos(theta) * r * R).toFixed(1)}px`,
          "--y": `${(y * R).toFixed(1)}px`,
          "--z": `${(Math.sin(theta) * r * R).toFixed(1)}px`,
          color: "var(--accent)",
        }}
      />
    );
  }
  return (
    <div>
      <div className="globe-wrap">
        <div className="globe-glow" />
        <div className="globe">{dots}</div>
      </div>
      <div className="globe-label">Arima Global Markets</div>
    </div>
  );
}

export default function Dashboard({ authed, showToast, addNotification }) {
  const t = useT();
  const status = usePolling(authed ? "/bots/status" : null, 10000);
  const mode = status.data?.mode || "paper";
  const perf = usePolling(authed ? `/bots/performance?mode=${mode}` : null, 8000);
  const open = usePolling(authed ? "/trades?status=open&limit=50" : null, 6000);
  const { data: prices } = usePolling("/market/prices", 6000);
  const { data: sentiment } = usePolling("/market/sentiment", 15000);
  const { data: signals } = usePolling(authed ? "/bots/my-signals" : "/bots/signals", 10000);
  const { data: news } = usePolling("/market/news", 60000);
  const { data: regime } = usePolling(authed ? "/bots/market-regime" : null, 30000);
  const { data: cryptoScreener } = usePolling("/screeners/crypto", 30000);
  const { data: mtfSignals } = usePolling("/bots/mtf-signals", 30000);
  const { data: legacySignals } = usePolling("/legacy/signals?limit=20", 15000);
  const [ask, setAsk] = useState(false);
  const [msg, setMsg] = useState("");

  const s = status.data, p = perf.data;
  const priceOf = Object.fromEntries((prices || []).map((x) => [x.symbol, x.price]));
  const mood = Object.fromEntries((sentiment || []).map((x) => [x.symbol, x]));

  async function act(fn) {
    setMsg("");
    try {
      await fn();
      if (showToast) showToast(t("Action completed successfully"), "success");
      if (addNotification) addNotification(t("Action completed successfully"), "success");
    } catch (e) {
      setMsg(e.message);
      if (showToast) showToast(e.message, "error", t("Error"));
      if (addNotification) addNotification(e.message, "error");
    }
    status.refresh(); open.refresh(); perf.refresh();
  }
  const toggle = () =>
    act(() => api("/bots/toggle", { method: "POST", body: JSON.stringify({ enabled: !s.enabled }) }));
  const closeAll = () => {
    setAsk(false);
    act(async () => {
      const r = await api("/trades/close-all", { method: "POST" });
      setMsg(r.errors.length ? r.errors.join(" · ") : t("Closed {{count}} position(s). Bot stopped.", { count: r.closed }));
    });
  };

  return (
    <div className="grid">
      {!authed && (
        <>
          {/* Hero Section - AvaTrade Style */}
          <section className="landing-hero wide">
            <div className="landing-hero-content">
              <span className="tag paper">{t("TRADE WITH CONFIDENCE")}</span>
              <h1>{t("Choose Your Ideal")}<br />{t("Trading Platform")}</h1>
              <p>
                {t("Our comprehensive range of 8 automated trading bots is built to suit your unique objectives — from conservative dip-buying to high-frequency breakouts. Select the perfect strategy for your goals and experience level.")}
              </p>
              <div className="landing-cta">
                <button className="btn-primary btn-large" onClick={() => document.querySelector('.btn-primary')?.click()}>
                  {t("Register Now — €1/year Pro")}
                </button>
                <span className="muted small">{t("No credit card required for paper trading")}</span>
              </div>
            </div>
            <div className="landing-hero-globe">
              <Globe />
            </div>
          </section>

          {/* Trade With Confidence */}
          <section className="landing-section wide center">
            <h2>{t("Trade With Confidence!")}</h2>
            <p className="landing-text">
              {t("Whether you're a new trader or experienced, whether you seek automated algorithms, momentum strategies, or mean-reversion — Arima offers a bot tailored to your needs. Our diverse selection of 8 strategies caters to your requirements, complemented by advanced ML ensemble, risk management, and low-cost execution.")}
            </p>
          </section>

          {/* Profit From Volatility */}
          <section className="landing-section wide">
            <div className="landing-split">
              <div>
                <h2>{t("Profit From Market Moves")}</h2>
                <p className="landing-text">
                  {t("The markets are wild! With automated bots, you can profit when prices go up or down — as long as they are moving, our strategies can capitalise!")}
                </p>
                <ul className="landing-features">
                  <li>{t("✓ Breakout hunting on 1H/4H candles")}</li>
                  <li>{t("✓ EMA crossover trend following")}</li>
                  <li>{t("✓ Mean reversion & VWAP bounces")}</li>
                  <li>{t("✓ Stocks screener with 5Y profitability")}</li>
                </ul>
                <button className="btn-primary" onClick={() => document.querySelector('.btn-primary')?.click()}>
                  {t("Start Trading Now")}
                </button>
              </div>
              <div className="landing-visual">
                <div className="visual-card">
                  <div className="visual-title">{t("Live Signals")}</div>
                  <div className="visual-row"><span className="pill buy">BUY</span> BTC/USDT <span className="up">+2.4%</span></div>
                  <div className="visual-row"><span className="pill sell">SELL</span> ETH/USDT <span className="down">-1.2%</span></div>
                  <div className="visual-row"><span className="pill buy">BREAKOUT</span> SOL/USDT <span className="up">+5.1%</span></div>
                  <div className="visual-row"><span className="pill buy">EMA CROSS</span> BNB/USDT <span className="up">+1.8%</span></div>
                </div>
              </div>
            </div>
          </section>

          {/* Platform Showcase */}
          <section className="landing-section wide">
            <h2 className="center">{t("Our Elite Range of Trading Bots")}</h2>
            <p className="landing-text center">
              {t("Arima distinguishes itself by providing eight versatile automated strategies, from conservative daily dip-buying to high-frequency 15-minute VWAP bounces. Traders can select the bot that precisely matches their individual requirements.")}
            </p>
            <div className="platform-grid">
              <div className="platform-card">
                <div className="platform-icon">📉</div>
                <h3>ArimaSNA22 · {t("Dip Buyer")}</h3>
                <p>{t("Daily candles. Buys sharp dips in uptrend (RSI < 25). Conservative, wide stops.")}</p>
                <span className="tag">{t("1D · Low Frequency")}</span>
              </div>
              <div className="platform-card">
                <div className="platform-icon">📈</div>
                <h3>CryptoLive7AI · {t("Trend Target")}</h3>
                <p>{t("Daily momentum. Buys strength above 50-day avg. 3x ATR target, 4x stop.")}</p>
                <span className="tag">{t("1D · Momentum")}</span>
              </div>
              <div className="platform-card">
                <div className="platform-icon">⚡</div>
                <h3>{t("EMA Cross 4H")}</h3>
                <p>{t("4-hour EMA(9/21) crossover with volume confirmation. Trend-following entries.")}</p>
                <span className="tag">{t("4H · Trend")}</span>
              </div>
              <div className="platform-card">
                <div className="platform-icon">🎯</div>
                <h3>{t("Breakout 1H")}</h3>
                <p>{t("1-hour breakout above 20-bar high. Catches momentum moves early with volume.")}</p>
                <span className="tag">{t("1H · Breakout")}</span>
              </div>
              <div className="platform-card">
                <div className="platform-icon">🔄</div>
                <h3>{t("Mean Reversion 1H")}</h3>
                <p>{t("Bollinger Band bounce. Buys at lower band, exits at middle. High frequency.")}</p>
                <span className="tag">{t("1H · Mean Reversion")}</span>
              </div>
              <div className="platform-card">
                <div className="platform-icon">💧</div>
                <h3>{t("VWAP Bounce 15m")}</h3>
                <p>{t("15-minute VWAP bounce strategy. Highest frequency, tight 2x ATR stops.")}</p>
                <span className="tag">{t("15m · High Frequency")}</span>
              </div>
              <div className="platform-card">
                <div className="platform-icon">📊</div>
                <h3>{t("Pullback 4H")}</h3>
                <p>{t("4-hour RSI pullback in uptrend. RSI(14) < 35 entry, balanced approach.")}</p>
                <span className="tag">{t("4H · Pullback")}</span>
              </div>
              <div className="platform-card">
                <div className="platform-icon">🏦</div>
                <h3>{t("Stocks Screener")}</h3>
                <p>{t("Yahoo Finance stocks with 5Y profitability analysis and expected prices.")}</p>
                <span className="tag">{t("Stocks · Analysis")}</span>
              </div>
            </div>
          </section>

          {/* Trust Section */}
          <section className="landing-section wide">
            <div className="landing-split">
              <div>
                <h2>{t("You Are in Safe Hands")}</h2>
                <p className="landing-text">
                  {t("At Arima, traders relish exceptional security in their trading pursuits. Your API credentials are encrypted with Fernet AES-256. We never store plaintext keys. Paper trading lets you test risk-free.")}
                </p>
                <ul className="landing-features">
                  <li>{t("🔒 AES-256 encrypted API credentials")}</li>
                  <li>{t("🛡️ Daily loss circuit breaker")}</li>
                  <li>{t("⚖️ Kelly Criterion position sizing")}</li>
                  <li>{t("📊 Real-time risk monitoring (Sharpe, Sortino)")}</li>
                </ul>
                <button className="btn-primary" onClick={() => document.querySelector('.btn-primary')?.click()}>
                  {t("Register Now")}
                </button>
              </div>
              <div className="trust-badges">
                <div className="trust-badge">🔐 Fernet AES-256</div>
                <div className="trust-badge">🛡️ JWT + bcrypt</div>
                <div className="trust-badge">{t("⚡ Rate Limited")}</div>
                <div className="trust-badge">{t("🧪 Paper Trading")}</div>
                <div className="trust-badge">{t("📈 ML Ensemble")}</div>
                <div className="trust-badge">{t("🎛️ Risk Manager")}</div>
              </div>
            </div>
          </section>

          {/* Reviews */}
          <section className="landing-section wide">
            <h2 className="center">{t("Reviews & Customer Satisfaction")}</h2>
            <div className="reviews-grid">
              <div className="review-card">
                <p>{t('"Bot that combines everything! The EMA cross bot catches trends perfectly."')}</p>
                <strong>Dave S.</strong>
                <span className="stars">★★★★★</span>
              </div>
              <div className="review-card">
                <p>{t('"Tremendous support. The screener found breakouts I would have missed."')}</p>
                <strong>Ndumiso M.</strong>
                <span className="stars">★★★★★</span>
              </div>
              <div className="review-card">
                <p>{t('"Great experience with smooth execution. Lots of instruments to trade."')}</p>
                <strong>Martins O.</strong>
                <span className="stars">★★★★★</span>
              </div>
              <div className="review-card">
                <p>{t('"Professional and patient. The risk calculator saved me from over-leveraging."')}</p>
                <strong>John K.</strong>
                <span className="stars">★★★★★</span>
              </div>
              <div className="review-card">
                <p>{t('"Gives me peace of mind. Encrypted keys and daily loss limits protect my account."')}</p>
                <strong>Eric W.</strong>
                <span className="stars">★★★★★</span>
              </div>
              <div className="review-card">
                <p>{t('"Fantastic platform! Fully recommend the ML metrics dashboard."')}</p>
                <strong>Richard D.</strong>
                <span className="stars">★★★★★</span>
              </div>
            </div>
          </section>

          {/* Benefits Grid */}
          <section className="landing-section wide">
            <h2 className="center">{t("Weigh All Options and Choose Wisely!")}</h2>
            <p className="landing-text center">
              {t("In your pursuit of the optimal trading platform, remember the significance of broker selection. Choose a trustworthy, secure partner with an outstanding reputation. Arima meets these criteria with competitive fees, robust risk management tools, and automated trading.")}
            </p>
            <div className="benefits-grid">
              <div className="benefit-item">
                <div className="benefit-icon">🏆</div>
                <h3>{t("Advanced ML Ensemble")}</h3>
                <p>{t("LightGBM, River online learning & ONNX models with dynamic weighting based on performance.")}</p>
              </div>
              <div className="benefit-item">
                <div className="benefit-icon">🌍</div>
                <h3>{t("Crypto & Stocks")}</h3>
                <p>{t("6 crypto pairs + 10 stocks via Yahoo Finance. Screeners for breakouts and 5Y profitability.")}</p>
              </div>
              <div className="benefit-item">
                <div className="benefit-icon">🔒</div>
                <h3>{t("Highly Secure")}</h3>
                <p>{t("AES-256 encrypted credentials, JWT auth, CSRF protection, rate limiting.")}</p>
              </div>
              <div className="benefit-item">
                <div className="benefit-icon">🎁</div>
                <h3>{t("Only €1/year Pro")}</h3>
                <p>{t("All bots, screeners, analytics, and live trading — as cheap as a coffee per year.")}</p>
              </div>
              <div className="benefit-item">
                <div className="benefit-icon">📞</div>
                <h3>{t("Real-Time Alerts")}</h3>
                <p>{t("WebSocket streaming, price alerts, Telegram notifications for signals and exits.")}</p>
              </div>
              <div className="benefit-item">
                <div className="benefit-icon">📚</div>
                <h3>{t("Smart Analytics")}</h3>
                <p>{t("Sharpe, Sortino, Calmar ratios. Multi-timeframe signals. Market regime detection.")}</p>
              </div>
            </div>
            <div className="center" style={{ marginTop: 24 }}>
              <button className="btn-primary btn-large" onClick={() => document.querySelector('.btn-primary')?.click()}>
                {t("Register Now")}
              </button>
            </div>
          </section>

          {/* Share / marketing */}
          <section className="landing-section wide center">
            <h2>{t("Tell Other Traders")}</h2>
            <p className="landing-text">
              {t("Found Arima useful? Share it — paper trading is free, and Pro is €1/year, as cheap as a coffee.")}
            </p>
            <ShareButtons />
          </section>

          {/* Risk Disclosure */}
          <section className="landing-section wide risk-disclosure">
            <p className="small muted">
              {t("Trading involves substantial risk of loss and is not suitable for all investors. Past performance is not indicative of future results. Read our risk disclosure before trading. Arima provides automated signals and tools — you are responsible for your trading decisions.")}
            </p>
          </section>
        </>
      )}

      {authed && (
        <>
          <section className={`hero wide ${mode}`}>
            <div>
              <span className={`tag ${mode}`}>{mode === "live" ? t("LIVE · real money") : t("PAPER · simulated")}</span>
              <h1>{s ? s.bot : t("Loading…")}</h1>
              {s && (
                <p>
                  {s.enabled ? t("Watching") : t("Stopped")} · {s.timeframe} {t("candles")} ·{" "}
                  {s.auto_trade ? t("auto-trade on") : <>{t("signals only")} (<Link to="/settings">{t("turn on auto-trade")}</Link>)</>}
                </p>
              )}
            </div>
            {s && (
              <div className="hero-actions">
                <button onClick={toggle}>{s.enabled ? t("Pause new entries") : t("Start bot")}</button>
                <button className="danger" onClick={() => setAsk(true)}>{t("Close all")}</button>
              </div>
            )}
          </section>
          {msg && <p className="notice wide" role="status">{msg}</p>}

          <div className="stats wide">
            <Stat label={mode === "paper" ? t("Paper balance") : t("Realized PnL")}
              value={money(mode === "paper" ? p?.balance : p?.realized)} />
            <Stat label={t("Open PnL")} value={money(p?.unrealized, true)} className={tone(p?.unrealized)} />
            <Stat label={t("Today")} value={money(p?.today, true)} className={tone(p?.today)} />
            <Stat label={t("Win rate")} value={pct(p?.win_rate)} note={t("{{count}} closed trades", { count: p?.closed_trades ?? 0 })} />
            <Stat label={t("Profit factor")} value={p?.profit_factor?.toFixed(2) ?? "—"} note={t("above 1 = profitable")} />
          </div>

          {regime && (
            <Card title={t("Market Regime")} wide>
              <div style={{ display: "flex", alignItems: "center", gap: "16px" }}>
                <div style={{
                  padding: "8px 16px",
                  borderRadius: "8px",
                  background: regime.current_regime.includes("bullish") ? "var(--up)" :
                              regime.current_regime.includes("bearish") ? "var(--down)" :
                              "var(--muted)",
                  color: "white",
                  fontWeight: "600",
                  fontSize: "14px",
                }}>
                  {t(regime.current_regime.replace("_", " ").toUpperCase())}
                </div>
                <div>
                  <p className="muted small">{t("Regime changes:")} {regime.regime_changes}</p>
                  <Link to="/ml-metrics" className="muted small">{t("View ML Metrics →")}</Link>
                </div>
              </div>
            </Card>
          )}

          <Card title={t("Open positions")} wide>
            {open.data?.trades.length ? (
              <div className="scroll">
                <table className="table">
                  <thead><tr><th>{t("Coin")}</th><th>{t("Side")}</th><th>{t("Entry")}</th><th>{t("Now")}</th><th>{t("Stop")}</th><th>{t("Target")}</th><th>{t("Change")}</th><th>{t("Mode")}</th><th></th></tr></thead>
                  <tbody>
                    {open.data.trades.map((tr) => {
                      const now = priceOf[tr.symbol];
                      const chg = now ? (now / tr.price - 1) * (tr.side === "buy" ? 1 : -1) : null;
                      return (
                        <tr key={tr.id}>
                          <td><b>{coin(tr.symbol)}</b></td>
                          <td><span className={`pill ${tr.side}`}>{t(tr.side)}</span></td>
                          <td>{px(tr.price)}</td><td>{px(now)}</td>
                          <td>{px(tr.stop_price)}</td><td>{px(tr.take_price)}</td>
                          <td className={tone(chg)}>{pct(chg, 2)}</td>
                          <td>{t(tr.mode)}</td>
                          <td><button className="linklike" onClick={() => act(() => api(`/trades/${tr.id}/close`, { method: "POST" }))}>{t("Close")}</button></td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            ) : <p className="empty">{t("No open positions. Daily strategies often wait several days for a setup.")}</p>}
          </Card>

          <Card title={t("Equity curve ({{mode}})", { mode })}>
            <LineChart label="Equity curve" points={p?.equity_curve.map((x) => x[1])} format={(v) => money(v)} />
          </Card>

          {open.data?.trades.length > 0 && (
            <Card title={t("Portfolio Allocation")}>
              <PieChart
                data={open.data.trades.map((tr) => {
                  const now = priceOf[tr.symbol] || tr.price;
                  const value = tr.amount * now;
                  return {
                    label: tr.symbol.replace("/USDT", ""),
                    value: value,
                    color: tr.symbol === "BTC/USDT" ? "#f7931a" :
                           tr.symbol === "ETH/USDT" ? "#627eea" :
                           tr.symbol === "SOL/USDT" ? "#00ffa3" :
                           tr.symbol === "BNB/USDT" ? "#f3ba2f" :
                           tr.symbol === "XRP/USDT" ? "#23292f" :
                           "#5b9fff",
                  };
                })}
                size={150}
              />
            </Card>
          )}
        </>
      )}

      <Card title={t("Signals")}>
        {signals?.length ? (
          <ul className="list">
            {signals.slice(0, 6).map((x, i) => (
              <li key={i}>
                <span className={`pill ${x.side}`}>{t(x.side)}</span><b>{coin(x.symbol)}</b>
                <span className="muted grow">{t(x.reason)}</span><span className="muted">{when(x.timestamp)}</span>
              </li>
            ))}
          </ul>
        ) : <p className="empty">{t("No entry setup on the latest closed candle.")}</p>}
      </Card>

      <Card title={t("External bots")} wide>
        {legacySignals?.length ? (
          <div className="scroll">
            <table className="table">
              <thead><tr><th>{t("Time")}</th><th>{t("Bot")}</th><th>{t("Symbol")}</th><th>{t("Side")}</th><th>{t("Entry")}</th><th>{t("TP")}</th><th>{t("SL")}</th><th>{t("Conf")}</th><th>{t("Regime")}</th><th>{t("Outcome")}</th></tr></thead>
              <tbody>
                {legacySignals.slice(0, 15).map((x, i) => (
                  <tr key={i}>
                    <td className="muted small">{when(x.ts)}</td>
                    <td><span className="pill" style={{ background: "var(--panel2)", color: "var(--muted)" }}>{x.source}</span></td>
                    <td><b>{coin(x.symbol)}</b></td>
                    <td><span className={`pill ${x.side}`}>{t(x.side)}</span></td>
                    <td>{x.entry ? px(x.entry) : "—"}</td>
                    <td>{x.tp ? px(x.tp) : "—"}</td>
                    <td>{x.sl ? px(x.sl) : "—"}</td>
                    <td>{x.confidence != null ? `${(x.confidence * 100).toFixed(0)}%` : "—"}</td>
                    <td className="muted small">{x.regime || "—"}</td>
                    <td>{x.outcome ? <span className={x.outcome === "win" ? "up" : x.outcome === "loss" ? "down" : "muted"}>{x.outcome}{x.r_multiple != null ? ` ${x.r_multiple >= 0 ? "+" : ""}${x.r_multiple.toFixed(2)}R` : ""}</span> : <span className="muted">—</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <p className="empty">{t("No external bot signals yet. The standalone bots write to their own folder; signals appear here once they fire.")}</p>}
      </Card>

      <Card title={t("Market")} wide>
        {prices?.length ? (
          <div className="scroll">
            <table className="table">
              <thead><tr><th>{t("Coin")}</th><th>{t("Price")}</th><th>{t("24h")}</th><th>{t("Sentiment")}</th></tr></thead>
              <tbody>
                {prices.map((x) => (
                  <tr key={x.symbol}>
                    <td><b>{coin(x.symbol)}</b></td><td>${px(x.price)}</td>
                    <td className={tone(x.change_24h)}>{x.change_24h > 0 ? "+" : ""}{x.change_24h.toFixed(2)}%</td>
                    <td>{mood[x.symbol] && <span className={`badge ${mood[x.symbol].label}`}>{t(mood[x.symbol].label)}</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <p className="empty">{t("Waiting for exchange prices…")}</p>}
      </Card>

      <Card title={t("News")} wide>
        {news?.length ? (
          <ul className="list">
            {news.slice(0, 8).map((n, i) => (
              <li key={i}>
                <a className="grow" href={/^https?:\/\//.test(n.url) ? n.url : undefined} target="_blank" rel="noreferrer">{n.title}</a>
                <span className="muted">{n.source}</span>
              </li>
            ))}
          </ul>
        ) : <p className="empty">{t("No headlines right now.")}</p>}
      </Card>

      {/* Crypto Screener Preview */}
      <Card title={t("Crypto Screener")}>
        {cryptoScreener?.results?.length ? (
          <div>
            {cryptoScreener.results.slice(0, 4).map((r) => (
              <div key={r.symbol} style={{ display: "flex", justifyContent: "space-between", padding: "6px 0", borderBottom: "1px solid var(--border)" }}>
                <span><strong>{r.symbol.replace("/USDT", "")}</strong></span>
                <span>
                  {r.signals.map((s) => (
                    <span key={s} className="pill buy" style={{ marginRight: 4, fontSize: 10 }}>{s}</span>
                  ))}
                </span>
                <span className={r.change_24h >= 0 ? "up" : "down"}>
                  {r.change_24h >= 0 ? "+" : ""}{r.change_24h?.toFixed(1)}%
                </span>
              </div>
            ))}
            <Link to="/screeners" className="muted small" style={{ display: "block", marginTop: 8 }}>{t("View all →")}</Link>
          </div>
        ) : <p className="empty">{t("Scanning for breakouts…")}</p>}
      </Card>

      {/* Multi-Timeframe Signals */}
      <Card title={t("MTF Signals")}>
        {mtfSignals?.results?.length ? (
          <div>
            {mtfSignals.results.slice(0, 4).map((r) => (
              <div key={r.symbol} style={{ display: "flex", justifyContent: "space-between", padding: "6px 0", borderBottom: "1px solid var(--border)" }}>
                <span><strong>{r.symbol.replace("/USDT", "")}</strong></span>
                <span className={`pill ${r.signal.includes("BUY") ? "buy" : r.signal.includes("SELL") ? "sell" : ""}`}>
                  {r.signal}
                </span>
                <span className="muted small">
                  {r.confluence.bullish}↑ {r.confluence.bearish}↓
                </span>
              </div>
            ))}
            <Link to="/analytics" className="muted small" style={{ display: "block", marginTop: 8 }}>{t("Full analysis →")}</Link>
          </div>
        ) : <p className="empty">{t("Loading MTF signals…")}</p>}
      </Card>

      {ask && (
        <Confirm title={t("Close all positions?")} danger yes={t("Close all")} onNo={() => setAsk(false)} onYes={closeAll}>
          {t("This stops the bot and closes every open position at the market price.")}
        </Confirm>
      )}
    </div>
  );
}
