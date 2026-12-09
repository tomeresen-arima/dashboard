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

export function LineChart({ points, label, format = (v) => v.toFixed(2) }) {
  if (!points || points.length < 2)
    return <p className="empty">The curve appears after two closed trades.</p>;
  const w = 600, h = 140;
  const min = Math.min(...points), max = Math.max(...points), range = max - min || 1;
  const d = points
    .map((p, i) => `${i ? "L" : "M"}${((i / (points.length - 1)) * w).toFixed(1)},${(h - 6 - ((p - min) / range) * (h - 12)).toFixed(1)}`)
    .join(" ");
  const up = points[points.length - 1] >= points[0];
  return (
    <figure className="chart">
      <svg viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none" role="img" aria-label={label}>
        <path d={d} fill="none" stroke={up ? "var(--up)" : "var(--down)"} strokeWidth="2" vectorEffect="non-scaling-stroke" />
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
