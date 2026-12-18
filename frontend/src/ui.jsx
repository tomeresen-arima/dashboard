import React, { useState } from "react";
import { useT } from "./i18n/index.jsx";

export function money(v, withSign = false) {
  if (v == null) return "—";
  const s = (v < 0 ? "-" : withSign && v > 0 ? "+" : "") + "$" + Math.abs(v).toFixed(2);
  return s;
}

export function pct(v, dp = 1) {
  if (v == null) return "—";
  return (v * 100).toFixed(dp) + "%";
}

export function px(v) {
  if (v == null) return "—";
  return v.toFixed(v < 1 ? 4 : 2);
}

export function coin(s) {
  return s?.replace("/USDT", "") || s;
}

export const COINS = ["BTC/USDT", "ETH/USDT", "SOL/USDT", "BNB/USDT", "XRP/USDT", "DOGE/USDT", "ZEC/USDT", "HYPE/USDT", "PEPE/USDT", "SUI/USDT", "LINK/USDT"];

export function tone(v) {
  if (v == null) return "";
  return v > 0 ? "up" : v < 0 ? "down" : "";
}

export function when(d) {
  if (!d) return "";
  const date = new Date(d);
  return date.toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
}

export function Card({ title, children, wide, extra, center }) {
  return (
    <section className={`card ${wide ? "wide" : ""} ${center ? "center" : ""}`}>
      <div className="card-header">
        <h2>{title}</h2>
        {extra && <div className="card-extra">{extra}</div>}
      </div>
      {children}
    </section>
  );
}

export function Stat({ label, value, note, className }) {
  return (
    <div className={`stat ${className || ""}`}>
      <span className="muted">{label}</span>
      <strong>{value}</strong>
      {note && <small className="muted">{note}</small>}
    </div>
  );
}

export function LineChart({ points, label, format = (v) => v.toFixed(2), showArea = false }) {
  const t = useT();
  if (!points || points.length < 2)
    return <p className="empty">{t("The curve appears after two closed trades.")}</p>;
  const w = 600, h = 140;
  const min = Math.min(...points), max = Math.max(...points), range = max - min || 1;
  const d = points
    .map((p, i) => `${i ? "L" : "M"}${((i / (points.length - 1)) * w).toFixed(1)},${(h - 6 - ((p - min) / range) * (h - 12)).toFixed(1)}`)
    .join(" ");
  const up = points[points.length - 1] >= points[0];
  const areaPath = showArea ? `${d} L${w},${h} L0,${h} Z` : null;
  return (
    <figure className="chart">
      <svg viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none" role="img" aria-label={label}>
        {showArea && areaPath && (
          <path
            d={areaPath}
            fill={up ? "rgba(22,199,132,0.1)" : "rgba(234,57,67,0.1)"}
            stroke="none"
          />
        )}
        <path d={d} fill="none" stroke={up ? "var(--up)" : "var(--down)"} strokeWidth="2" vectorEffect="non-scaling-stroke" />
        {[0.25, 0.5, 0.75].map((pct) => (
          <line
            key={pct}
            x1="0"
            y1={h * pct}
            x2={w}
            y2={h * pct}
            stroke="var(--border)"
            strokeWidth="0.5"
            strokeDasharray="4 4"
          />
        ))}
      </svg>
      <figcaption>
        <span>{t("Low")} {format(min)}</span>
        <span>{t("High")} {format(max)}</span>
        <span>{t("Now")} {format(points[points.length - 1])}</span>
      </figcaption>
    </figure>
  );
}

export function Confirm({ title, children, onYes, onNo, yes = "Confirm", danger }) {
  const t = useT();
  return (
    <div className="modal-overlay" onClick={onNo}>
      <div className="modal" role="dialog" aria-modal="true" aria-label={title} onClick={(e) => e.stopPropagation()}>
        <h3>{title}</h3>
        <p>{children}</p>
        <div className="modal-actions">
          <button className="ghost" onClick={onNo}>{t("Cancel")}</button>
          <button className={danger ? "danger" : ""} onClick={onYes}>{yes === "Confirm" ? t("Confirm") : yes}</button>
        </div>
      </div>
    </div>
  );
}

export function ProgressBar({ value, max = 100, label = "", color = "var(--accent)" }) {
  const percentage = Math.min(100, Math.max(0, (value / max) * 100));
  return (
    <div style={{ display: "flex", alignItems: "center", gap: "8px", width: "100%" }}>
      {label && <span className="muted small" style={{ minWidth: "60px" }}>{label}</span>}
      <div style={{ flex: 1, height: "8px", background: "var(--panel2)", borderRadius: "4px", overflow: "hidden" }}>
        <div
          style={{
            width: `${percentage}%`,
            height: "100%",
            background: color,
            transition: "width 0.3s ease",
          }}
        />
      </div>
      <span className="muted small" style={{ minWidth: "40px", textAlign: "right" }}>{percentage.toFixed(0)}%</span>
    </div>
  );
}

export function StatCard({ label, value, change, icon, color = "var(--accent)" }) {
  return (
    <div className="stat-card" style={{ borderColor: color }}>
      <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
        {icon && <span style={{ fontSize: "20px" }}>{icon}</span>}
        <span className="muted">{label}</span>
      </div>
      <strong style={{ fontSize: "24px", margin: "4px 0" }}>{value}</strong>
      {change !== undefined && (
        <span className={change >= 0 ? "up" : "down"} style={{ fontSize: "14px" }}>
          {change >= 0 ? "+" : ""}{change.toFixed(2)}%
        </span>
      )}
    </div>
  );
}

export function PieChart({ data, size = 120 }) {
  const t = useT();
  if (!data || data.length === 0) return <p className="empty">{t("No data")}</p>;

  const total = data.reduce((sum, d) => sum + d.value, 0);
  let cumulativePercent = 0;

  const paths = data.map((d, i) => {
    const percent = d.value / total;
    const startPercent = cumulativePercent;
    cumulativePercent += percent;
    const endPercent = cumulativePercent;

    const startAngle = startPercent * 2 * Math.PI - Math.PI / 2;
    const endAngle = endPercent * 2 * Math.PI - Math.PI / 2;

    const x1 = 50 + 40 * Math.cos(startAngle);
    const y1 = 50 + 40 * Math.sin(startAngle);
    const x2 = 50 + 40 * Math.cos(endAngle);
    const y2 = 50 + 40 * Math.sin(endAngle);

    const largeArcFlag = percent > 0.5 ? 1 : 0;

    const path = percent === 1
      ? `M 50 10 A 40 40 0 1 1 50 90 A 40 40 0 1 1 50 10`
      : `M 50 50 L ${x1} ${y1} A 40 40 0 ${largeArcFlag} 1 ${x2} ${y2} Z`;

    return (
      <g key={i}>
        <path d={path} fill={d.color} stroke="var(--panel)" strokeWidth="1" />
        {percent > 0.1 && (
          <text
            x={50 + 25 * Math.cos((startAngle + endAngle) / 2)}
            y={50 + 25 * Math.sin((startAngle + endAngle) / 2)}
            fill="white"
            fontSize="10"
            textAnchor="middle"
            dominantBaseline="middle"
          >
            {Math.round(percent * 100)}%
          </text>
        )}
      </g>
    );
  });

  return (
    <div style={{ display: "flex", alignItems: "center", gap: "16px" }}>
      <svg viewBox="0 0 100 100" width={size} height={size}>
        {paths}
      </svg>
      <div>
        {data.map((d, i) => (
          <div key={i} style={{ display: "flex", alignItems: "center", gap: "8px", fontSize: "12px" }}>
            <div style={{ width: "12px", height: "12px", borderRadius: "50%", background: d.color }} />
            <span className="muted">{d.label}</span>
            <span>{d.value.toFixed(2)}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

export function CandlestickChart({ data, width = 600, height = 200 }) {
  const t = useT();
  if (!data || data.length === 0) return <p className="empty">{t("No candlestick data available")}</p>;

  const opens = data.map(d => d.open);
  const highs = data.map(d => d.high);
  const lows = data.map(d => d.low);
  const closes = data.map(d => d.close);
  
  const minPrice = Math.min(...lows);
  const maxPrice = Math.max(...highs);
  const priceRange = maxPrice - minPrice || 1;
  
  const candleWidth = (width - 60) / data.length;
  const padding = 30;

  const candles = data.map((d, i) => {
    const x = padding + i * candleWidth;
    const yOpen = height - padding - ((d.open - minPrice) / priceRange) * (height - 2 * padding);
    const yClose = height - padding - ((d.close - minPrice) / priceRange) * (height - 2 * padding);
    const yHigh = height - padding - ((d.high - minPrice) / priceRange) * (height - 2 * padding);
    const yLow = height - padding - ((d.low - minPrice) / priceRange) * (height - 2 * padding);
    
    const isUp = d.close >= d.open;
    const color = isUp ? "var(--up)" : "var(--down)";
    
    const bodyTop = Math.min(yOpen, yClose);
    const bodyBottom = Math.max(yOpen, yClose);
    const bodyHeight = Math.max(1, bodyBottom - bodyTop);
    
    return (
      <g key={i}>
        <line
          x1={x + candleWidth / 2}
          y1={yHigh}
          x2={x + candleWidth / 2}
          y2={yLow}
          stroke={color}
          strokeWidth="1"
        />
        <rect
          x={x + 2}
          y={bodyTop}
          width={Math.max(1, candleWidth - 4)}
          height={bodyHeight}
          fill={color}
          stroke="none"
        />
      </g>
    );
  });

  return (
    <figure className="chart">
      <svg viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none" role="img" aria-label={t("Candlestick chart")}>
        {candles}
        <line x1={padding} y1={height - padding} x2={width - padding} y2={height - padding} stroke="var(--border)" strokeWidth="1" />
        <line x1={padding} y1={padding} x2={padding} y2={height - padding} stroke="var(--border)" strokeWidth="1" />
        <text x={padding} y={padding - 5} fill="var(--muted)" fontSize="10">{maxPrice.toFixed(2)}</text>
        <text x={padding} y={height - padding + 15} fill="var(--muted)" fontSize="10">{minPrice.toFixed(2)}</text>
      </svg>
    </figure>
  );
}

export function DrawdownChart({ equityCurve, width = 600, height = 140 }) {
  const t = useT();
  if (!equityCurve || equityCurve.length < 2) return <p className="empty">{t("Need at least 2 data points for drawdown chart")}</p>;

  const values = equityCurve.map(p => p[1]);
  const peak = Math.max(...values);
  const runningPeak = [];
  let currentPeak = values[0];
  
  values.forEach(v => {
    currentPeak = Math.max(currentPeak, v);
    runningPeak.push(currentPeak);
  });
  
  const drawdowns = values.map((v, i) => ((v - runningPeak[i]) / runningPeak[i]) * 100);
  const maxDD = Math.min(...drawdowns);
  
  const w = width, h = height;
  const d = drawdowns
    .map((dd, i) => `${i ? "L" : "M"}${((i / (drawdowns.length - 1)) * w).toFixed(1)},${(h - 6 - ((dd - maxDD) / (0 - maxDD)) * (h - 12)).toFixed(1)}`)
    .join(" ");

  return (
    <figure className="chart">
      <svg viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none" role="img" aria-label={t("Drawdown chart")}>
        <path d={d} fill="rgba(234,57,67,0.2)" stroke="var(--down)" strokeWidth="2" vectorEffect="non-scaling-stroke" />
        <line x1="0" y1={h/2} x2={w} y2={h/2} stroke="var(--border)" strokeWidth="0.5" strokeDasharray="4 4" />
      </svg>
      <figcaption>
        <span>{t("Max DD")}: {maxDD.toFixed(2)}%</span>
        <span>{t("Current")}: {drawdowns[drawdowns.length - 1].toFixed(2)}%</span>
      </figcaption>
    </figure>
  );
}

export function ShareButtons({ text }) {
  const t = useT();
  const shareText = text ?? t("Arima Trading — automated crypto & stock bots, screeners and analytics. Pro €1/year, as cheap as a coffee!");
  const [copied, setCopied] = useState(false);
  const url = typeof window !== "undefined" ? window.location.href.split("#")[0] : "";
  const u = encodeURIComponent(url);
  const tt = encodeURIComponent(shareText);
  const links = [
    ["X (Twitter)", `https://twitter.com/intent/tweet?text=${tt}&url=${u}`],
    ["Facebook", `https://www.facebook.com/sharer/sharer.php?u=${u}`],
    ["LinkedIn", `https://www.linkedin.com/sharing/share-offsite/?url=${u}`],
    ["WhatsApp", `https://wa.me/?text=${tt}%20${u}`],
    ["Telegram", `https://t.me/share/url?url=${u}&text=${tt}`],
  ];
  async function copyLink() {
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch (_) {}
  }
  async function nativeShare() {
    try { await navigator.share({ title: "Arima Trading", text: shareText, url }); } catch (_) {}
  }
  return (
    <div className="share-row">
      {typeof navigator !== "undefined" && navigator.share && (
        <button type="button" className="pill buy" onClick={nativeShare}>{t("Share…")}</button>
      )}
      {links.map(([label, href]) => (
        <a key={label} className="pill buy" href={href} target="_blank" rel="noopener noreferrer">{label}</a>
      ))}
      <button type="button" className="pill buy" onClick={copyLink}>{copied ? t("Link copied ✓") : t("Copy link")}</button>
    </div>
  );
}

export function TickerBanner({ items, speed = 30 }) {
  if (!items || items.length === 0) return null;

  const tickerContent = items.map((item, index) => {
    if (item.type === "price") {
      return (
        <span key={index} className="ticker-item">
          <span className="ticker-symbol">{item.symbol}</span>
          <span className={`ticker-value ${item.change >= 0 ? "up" : "down"}`}>
            ${item.price?.toFixed(2)}
          </span>
          <span className={`ticker-change ${item.change >= 0 ? "up" : "down"}`}>
            {item.change >= 0 ? "+" : ""}{item.change?.toFixed(2)}%
          </span>
        </span>
      );
    } else if (item.type === "news") {
      return (
        <span key={index} className="ticker-item ticker-news">
          <span className="ticker-label">📰</span>
          <span className="ticker-title">{item.title}</span>
          <span className="ticker-source">{item.source}</span>
        </span>
      );
    } else if (item.type === "sentiment") {
      return (
        <span key={index} className="ticker-item ticker-sentiment">
          <span className="ticker-symbol">{item.symbol}</span>
          <span className={`ticker-badge ${item.label}`}>{item.label}</span>
          <span className="ticker-score">{item.score?.toFixed(2)}</span>
        </span>
      );
    }
    return null;
  });

  return (
    <div className="ticker-banner">
      <div className="ticker-track" style={{ animationDuration: `${speed}s` }}>
        {tickerContent}
        {tickerContent}
      </div>
    </div>
  );
}
