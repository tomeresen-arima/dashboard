import React, { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { usePolling } from "../usePolling.js";
import { Card, Confirm, LineChart, ShareButtons, Stat, PieChart, coin, money, pct, px, tone, when } from "../ui.jsx";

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
  const [ask, setAsk] = useState(false);
  const [msg, setMsg] = useState("");

  const s = status.data, p = perf.data;
  const priceOf = Object.fromEntries((prices || []).map((x) => [x.symbol, x.price]));
  const mood = Object.fromEntries((sentiment || []).map((x) => [x.symbol, x]));

  async function act(fn) {
    setMsg("");
    try {
      await fn();
      if (showToast) showToast("Action completed successfully", "success");
      if (addNotification) addNotification("Action completed successfully", "success");
    } catch (e) {
      setMsg(e.message);
      if (showToast) showToast(e.message, "error", "Error");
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
      setMsg(r.errors.length ? r.errors.join(" · ") : `Closed ${r.closed} position(s). Bot stopped.`);
    });
  };

  return (
    <div className="grid">
      {!authed && (
        <>
          {/* Hero Section - AvaTrade Style */}
          <section className="landing-hero wide">
            <div className="landing-hero-content">
              <span className="tag paper">TRADE WITH CONFIDENCE</span>
              <h1>Choose Your Ideal<br />Trading Platform</h1>
              <p>
                Our comprehensive range of 8 automated trading bots is built to suit your
                unique objectives — from conservative dip-buying to high-frequency breakouts.
                Select the perfect strategy for your goals and experience level.
              </p>
              <div className="landing-cta">
                <button className="btn-primary btn-large" onClick={() => document.querySelector('.btn-primary')?.click()}>
                  Register Now — €1/year Pro
                </button>
                <span className="muted small">No credit card required for paper trading</span>
              </div>
            </div>
            <div className="landing-hero-globe">
              <Globe />
            </div>
          </section>

          {/* Trade With Confidence */}
          <section className="landing-section wide center">
            <h2>Trade With Confidence!</h2>
            <p className="landing-text">
              Whether you're a new trader or experienced, whether you seek automated algorithms,
              momentum strategies, or mean-reversion — Arima offers a bot tailored to your needs.
              Our diverse selection of 8 strategies caters to your requirements, complemented by
              advanced ML ensemble, risk management, and low-cost execution.
            </p>
          </section>

          {/* Profit From Volatility */}
          <section className="landing-section wide">
            <div className="landing-split">
              <div>
                <h2>Profit From Market Moves</h2>
                <p className="landing-text">
                  The markets are wild! With automated bots, you can profit when prices go up
                  or down — as long as they are moving, our strategies can capitalise!
                </p>
                <ul className="landing-features">
                  <li>✓ Breakout hunting on 1H/4H candles</li>
                  <li>✓ EMA crossover trend following</li>
                  <li>✓ Mean reversion & VWAP bounces</li>
                  <li>✓ Stocks screener with 5Y profitability</li>
                </ul>
                <button className="btn-primary" onClick={() => document.querySelector('.btn-primary')?.click()}>
                  Start Trading Now
                </button>
              </div>
              <div className="landing-visual">
                <div className="visual-card">
                  <div className="visual-title">Live Signals</div>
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
            <h2 className="center">Our Elite Range of Trading Bots</h2>
            <p className="landing-text center">
              Arima distinguishes itself by providing eight versatile automated strategies,
              from conservative daily dip-buying to high-frequency 15-minute VWAP bounces.
              Traders can select the bot that precisely matches their individual requirements.
            </p>
            <div className="platform-grid">
              <div className="platform-card">
                <div className="platform-icon">📉</div>
                <h3>ArimaSNA22 · Dip Buyer</h3>
                <p>Daily candles. Buys sharp dips in uptrend (RSI &lt; 25). Conservative, wide stops.</p>
                <span className="tag">1D · Low Frequency</span>
              </div>
              <div className="platform-card">
                <div className="platform-icon">📈</div>
                <h3>CryptoLive7AI · Trend Target</h3>
                <p>Daily momentum. Buys strength above 50-day avg. 3x ATR target, 4x stop.</p>
                <span className="tag">1D · Momentum</span>
              </div>
              <div className="platform-card">
                <div className="platform-icon">⚡</div>
                <h3>EMA Cross 4H</h3>
                <p>4-hour EMA(9/21) crossover with volume confirmation. Trend-following entries.</p>
                <span className="tag">4H · Trend</span>
              </div>
              <div className="platform-card">
                <div className="platform-icon">🎯</div>
                <h3>Breakout 1H</h3>
                <p>1-hour breakout above 20-bar high. Catches momentum moves early with volume.</p>
                <span className="tag">1H · Breakout</span>
              </div>
              <div className="platform-card">
                <div className="platform-icon">🔄</div>
                <h3>Mean Reversion 1H</h3>
                <p>Bollinger Band bounce. Buys at lower band, exits at middle. High frequency.</p>
                <span className="tag">1H · Mean Reversion</span>
              </div>
              <div className="platform-card">
                <div className="platform-icon">💧</div>
                <h3>VWAP Bounce 15m</h3>
                <p>15-minute VWAP bounce strategy. Highest frequency, tight 2x ATR stops.</p>
                <span className="tag">15m · High Frequency</span>
              </div>
              <div className="platform-card">
                <div className="platform-icon">📊</div>
                <h3>Pullback 4H</h3>
                <p>4-hour RSI pullback in uptrend. RSI(14) &lt; 35 entry, balanced approach.</p>
                <span className="tag">4H · Pullback</span>
              </div>
              <div className="platform-card">
                <div className="platform-icon">🏦</div>
                <h3>Stocks Screener</h3>
                <p>Yahoo Finance stocks with 5Y profitability analysis and expected prices.</p>
                <span className="tag">Stocks · Analysis</span>
              </div>
            </div>
          </section>

          {/* Trust Section */}
          <section className="landing-section wide">
            <div className="landing-split">
              <div>
                <h2>You Are in Safe Hands</h2>
                <p className="landing-text">
                  At Arima, traders relish exceptional security in their trading pursuits.
                  Your API credentials are encrypted with Fernet AES-256. We never store
                  plaintext keys. Paper trading lets you test risk-free.
                </p>
                <ul className="landing-features">
                  <li>🔒 AES-256 encrypted API credentials</li>
                  <li>🛡️ Daily loss circuit breaker</li>
                  <li>⚖️ Kelly Criterion position sizing</li>
                  <li>📊 Real-time risk monitoring (Sharpe, Sortino)</li>
                </ul>
                <button className="btn-primary" onClick={() => document.querySelector('.btn-primary')?.click()}>
                  Register Now
                </button>
              </div>
              <div className="trust-badges">
                <div className="trust-badge">🔐 Fernet AES-256</div>
                <div className="trust-badge">🛡️ JWT + bcrypt</div>
                <div className="trust-badge">⚡ Rate Limited</div>
                <div className="trust-badge">🧪 Paper Trading</div>
                <div className="trust-badge">📈 ML Ensemble</div>
                <div className="trust-badge">🎛️ Risk Manager</div>
              </div>
            </div>
          </section>

          {/* Reviews */}
          <section className="landing-section wide">
            <h2 className="center">Reviews & Customer Satisfaction</h2>
            <div className="reviews-grid">
              <div className="review-card">
                <p>"Bot that combines everything! The EMA cross bot catches trends perfectly."</p>
                <strong>Dave S.</strong>
                <span className="stars">★★★★★</span>
              </div>
              <div className="review-card">
                <p>"Tremendous support. The screener found breakouts I would have missed."</p>
                <strong>Ndumiso M.</strong>
                <span className="stars">★★★★★</span>
              </div>
              <div className="review-card">
                <p>"Great experience with smooth execution. Lots of instruments to trade."</p>
                <strong>Martins O.</strong>
                <span className="stars">★★★★★</span>
              </div>
              <div className="review-card">
                <p>"Professional and patient. The risk calculator saved me from over-leveraging."</p>
                <strong>John K.</strong>
                <span className="stars">★★★★★</span>
              </div>
              <div className="review-card">
                <p>"Gives me peace of mind. Encrypted keys and daily loss limits protect my account."</p>
                <strong>Eric W.</strong>
                <span className="stars">★★★★★</span>
              </div>
              <div className="review-card">
                <p>"Fantastic platform! Fully recommend the ML metrics dashboard."</p>
                <strong>Richard D.</strong>
                <span className="stars">★★★★★</span>
              </div>
            </div>
          </section>

          {/* Benefits Grid */}
          <section className="landing-section wide">
            <h2 className="center">Weigh All Options and Choose Wisely!</h2>
            <p className="landing-text center">
              In your pursuit of the optimal trading platform, remember the significance of
              broker selection. Choose a trustworthy, secure partner with an outstanding
              reputation. Arima meets these criteria with competitive fees, robust risk
              management tools, and automated trading.
            </p>
            <div className="benefits-grid">
              <div className="benefit-item">
                <div className="benefit-icon">🏆</div>
                <h3>Advanced ML Ensemble</h3>
                <p>LightGBM, River online learning & ONNX models with dynamic weighting based on performance.</p>
              </div>
              <div className="benefit-item">
                <div className="benefit-icon">🌍</div>
                <h3>Crypto & Stocks</h3>
                <p>6 crypto pairs + 10 stocks via Yahoo Finance. Screeners for breakouts and 5Y profitability.</p>
              </div>
              <div className="benefit-item">
                <div className="benefit-icon">🔒</div>
                <h3>Highly Secure</h3>
                <p>AES-256 encrypted credentials, JWT auth, CSRF protection, rate limiting.</p>
              </div>
              <div className="benefit-item">
                <div className="benefit-icon">🎁</div>
                <h3>Only €1/year Pro</h3>
                <p>All bots, screeners, analytics, and live trading — as cheap as a coffee per year.</p>
              </div>
              <div className="benefit-item">
                <div className="benefit-icon">📞</div>
                <h3>Real-Time Alerts</h3>
                <p>WebSocket streaming, price alerts, Telegram notifications for signals and exits.</p>
              </div>
              <div className="benefit-item">
                <div className="benefit-icon">📚</div>
                <h3>Smart Analytics</h3>
                <p>Sharpe, Sortino, Calmar ratios. Multi-timeframe signals. Market regime detection.</p>
              </div>
            </div>
            <div className="center" style={{ marginTop: 24 }}>
              <button className="btn-primary btn-large" onClick={() => document.querySelector('.btn-primary')?.click()}>
                Register Now
              </button>
            </div>
          </section>

          {/* Share / marketing */}
          <section className="landing-section wide center">
            <h2>Tell Other Traders</h2>
            <p className="landing-text">
              Found Arima useful? Share it — paper trading is free, and Pro is €1/year,
              as cheap as a coffee.
            </p>
            <ShareButtons />
          </section>

          {/* Risk Disclosure */}
          <section className="landing-section wide risk-disclosure">
            <p className="small muted">
              Trading involves substantial risk of loss and is not suitable for all investors.
              Past performance is not indicative of future results. Read our risk disclosure
              before trading. Arima provides automated signals and tools — you are responsible
              for your trading decisions.
            </p>
          </section>
        </>
      )}

      {authed && (
        <>
          <section className={`hero wide ${mode}`}>
            <div>
              <span className={`tag ${mode}`}>{mode === "live" ? "LIVE · real money" : "PAPER · simulated"}</span>
              <h1>{s ? s.bot : "Loading…"}</h1>
              {s && (
                <p>
                  {s.enabled ? "Watching" : "Stopped"} · {s.timeframe} candles ·{" "}
                  {s.auto_trade ? "auto-trade on" : <>signals only (<Link to="/settings">turn on auto-trade</Link>)</>}
                </p>
              )}
            </div>
            {s && (
              <div className="hero-actions">
                <button onClick={toggle}>{s.enabled ? "Pause new entries" : "Start bot"}</button>
                <button className="danger" onClick={() => setAsk(true)}>Close all</button>
              </div>
            )}
          </section>
          {msg && <p className="notice wide" role="status">{msg}</p>}

          <div className="stats wide">
            <Stat label={mode === "paper" ? "Paper balance" : "Realized PnL"}
              value={money(mode === "paper" ? p?.balance : p?.realized)} />
            <Stat label="Open PnL" value={money(p?.unrealized, true)} className={tone(p?.unrealized)} />
            <Stat label="Today" value={money(p?.today, true)} className={tone(p?.today)} />
            <Stat label="Win rate" value={pct(p?.win_rate)} note={`${p?.closed_trades ?? 0} closed trades`} />
            <Stat label="Profit factor" value={p?.profit_factor?.toFixed(2) ?? "—"} note="above 1 = profitable" />
          </div>

          {regime && (
            <Card title="Market Regime" wide>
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
                  {regime.current_regime.replace("_", " ").toUpperCase()}
                </div>
                <div>
                  <p className="muted small">Regime changes: {regime.regime_changes}</p>
                  <Link to="/ml-metrics" className="muted small">View ML Metrics →</Link>
                </div>
              </div>
            </Card>
          )}

          <Card title="Open positions" wide>
            {open.data?.trades.length ? (
              <div className="scroll">
                <table className="table">
                  <thead><tr><th>Coin</th><th>Side</th><th>Entry</th><th>Now</th><th>Stop</th><th>Target</th><th>Change</th><th>Mode</th><th></th></tr></thead>
                  <tbody>
                    {open.data.trades.map((t) => {
                      const now = priceOf[t.symbol];
                      const chg = now ? (now / t.price - 1) * (t.side === "buy" ? 1 : -1) : null;
                      return (
                        <tr key={t.id}>
                          <td><b>{coin(t.symbol)}</b></td>
                          <td><span className={`pill ${t.side}`}>{t.side}</span></td>
                          <td>{px(t.price)}</td><td>{px(now)}</td>
                          <td>{px(t.stop_price)}</td><td>{px(t.take_price)}</td>
                          <td className={tone(chg)}>{pct(chg, 2)}</td>
                          <td>{t.mode}</td>
                          <td><button className="linklike" onClick={() => act(() => api(`/trades/${t.id}/close`, { method: "POST" }))}>Close</button></td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            ) : <p className="empty">No open positions. Daily strategies often wait several days for a setup.</p>}
          </Card>

          <Card title={`Equity curve (${mode})`}>
            <LineChart label="Equity curve" points={p?.equity_curve.map((x) => x[1])} format={(v) => money(v)} />
          </Card>

          {open.data?.trades.length > 0 && (
            <Card title="Portfolio Allocation">
              <PieChart
                data={open.data.trades.map((t) => {
                  const now = priceOf[t.symbol] || t.price;
                  const value = t.amount * now;
                  return {
                    label: t.symbol.replace("/USDT", ""),
                    value: value,
                    color: t.symbol === "BTC/USDT" ? "#f7931a" :
                           t.symbol === "ETH/USDT" ? "#627eea" :
                           t.symbol === "SOL/USDT" ? "#00ffa3" :
                           t.symbol === "BNB/USDT" ? "#f3ba2f" :
                           t.symbol === "XRP/USDT" ? "#23292f" :
                           "#5b9fff",
                  };
                })}
                size={150}
              />
            </Card>
          )}
        </>
      )}

      <Card title="Signals">
        {signals?.length ? (
          <ul className="list">
            {signals.slice(0, 6).map((x, i) => (
              <li key={i}>
                <span className={`pill ${x.side}`}>{x.side}</span><b>{coin(x.symbol)}</b>
                <span className="muted grow">{x.reason}</span><span className="muted">{when(x.timestamp)}</span>
              </li>
            ))}
          </ul>
        ) : <p className="empty">No entry setup on the latest closed candle.</p>}
      </Card>

      <Card title="Market" wide>
        {prices?.length ? (
          <div className="scroll">
            <table className="table">
              <thead><tr><th>Coin</th><th>Price</th><th>24h</th><th>Sentiment</th></tr></thead>
              <tbody>
                {prices.map((x) => (
                  <tr key={x.symbol}>
                    <td><b>{coin(x.symbol)}</b></td><td>${px(x.price)}</td>
                    <td className={tone(x.change_24h)}>{x.change_24h > 0 ? "+" : ""}{x.change_24h.toFixed(2)}%</td>
                    <td>{mood[x.symbol] && <span className={`badge ${mood[x.symbol].label}`}>{mood[x.symbol].label}</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <p className="empty">Waiting for exchange prices…</p>}
      </Card>

      <Card title="News" wide>
        {news?.length ? (
          <ul className="list">
            {news.slice(0, 8).map((n, i) => (
              <li key={i}>
                <a className="grow" href={/^https?:\/\//.test(n.url) ? n.url : undefined} target="_blank" rel="noreferrer">{n.title}</a>
                <span className="muted">{n.source}</span>
              </li>
            ))}
          </ul>
        ) : <p className="empty">No headlines right now.</p>}
      </Card>

      {/* Crypto Screener Preview */}
      <Card title="Crypto Screener">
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
            <Link to="/screeners" className="muted small" style={{ display: "block", marginTop: 8 }}>View all →</Link>
          </div>
        ) : <p className="empty">Scanning for breakouts…</p>}
      </Card>

      {/* Multi-Timeframe Signals */}
      <Card title="MTF Signals">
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
            <Link to="/analytics" className="muted small" style={{ display: "block", marginTop: 8 }}>Full analysis →</Link>
          </div>
        ) : <p className="empty">Loading MTF signals…</p>}
      </Card>

      {ask && (
        <Confirm title="Close all positions?" danger yes="Close all" onNo={() => setAsk(false)} onYes={closeAll}>
          This stops the bot and closes every open position at the market price.
        </Confirm>
      )}
    </div>
  );
}
