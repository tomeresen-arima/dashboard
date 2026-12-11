import React from "react";

export const COINS = ["BTC/USDT", "ETH/USDT", "SOL/USDT", "BNB/USDT", "XRP/USDT", "DOGE/USDT"];
export const coin = (s) => s.replace("/USDT", "");
export const money = (v, sign = false) =>
  v == null ? "—" : `${v < 0 ? "−" : sign && v > 0 ? "+" : ""}$${Math.abs(v).toFixed(2)}`;
export const pct = (v, digits = 1) => (v == null ? "—" : `${(v * 100).toFixed(digits)}%`);
export const px = (v) =>
  v == null ? "—" : v.toLocaleString(undefined, { maximumSignificantDigits: 6 });
export const tone = (v) => (v > 0 ? "up" : v < 0 ? "down" : "");
// SQLite returns UTC timestamps without a zone marker.
export const when = (iso) => {
  if (!iso) return "—";
  const d = new Date(/Z|[+-]\d\d:\d\d$/.test(iso) ? iso : iso + "Z");
  return d.toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
};

export function Card({ title, extra, wide, children }) {
  return (
    <section className={`card${wide ? " wide" : ""}`}>
      {(title || extra) && (
        <header className="card-head">
          <h2>{title}</h2>
          <div>{extra}</div>
        </header>
      )}
      {children}
    </section>
  );
}

export function Stat({ label, value, className = "", note }) {
  return (
    <div className="stat">
      <span>{label}</span>
      <strong className={className}>{value}</strong>
      {note && <em>{note}</em>}
    </div>
  );
}

export function LineChart({ points, label, format = (v) => v.toFixed(2), showArea = false }) {
  if (!points || points.length < 2)
    return <p className="empty">The curve appears after two closed trades.</p>;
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
        {/* Add grid lines */}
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
        <span>Low {format(min)}</span>
        <span>High {format(max)}</span>
        <span>Now {format(points[points.length - 1])}</span>
      </figcaption>
    </figure>
  );
}

export function Confirm({ title, children, onYes, onNo, yes = "Confirm", danger }) {
  return (
    <div className="modal-overlay" onClick={onNo}>
      <div className="modal" role="dialog" aria-modal="true" aria-label={title} onClick={(e) => e.stopPropagation()}>
        <h3>{title}</h3>
        <p>{children}</p>
        <div className="modal-actions">
          <button className="ghost" onClick={onNo}>Cancel</button>
          <button className={danger ? "danger" : ""} onClick={onYes}>{yes}</button>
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
  if (!data || data.length === 0) return <p className="empty">No data</p>;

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
