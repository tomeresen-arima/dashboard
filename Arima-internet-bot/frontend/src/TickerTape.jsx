import React from "react";
import { usePolling } from "./usePolling.js";
import { coin, pct, usd } from "./format.js";

export default function TickerTape() {
  const { data: prices } = usePolling("/market/prices", 6000);
  if (!prices?.length) return <div className="tape tape-empty" aria-hidden="true" />;

  const items = prices.map((p) => (
    <span className="tape-item" key={p.symbol}>
      <b>{coin(p.symbol)}</b>
      <span className="mono">{usd(p.price)}</span>
      <span className={`mono ${p.change_24h >= 0 ? "up" : "down"}`}>
        {pct(p.change_24h)}
      </span>
    </span>
  ));

  return (
    <div className="tape" aria-label="Live prices">
      <div className="tape-track">
        <div className="tape-run">{items}</div>
        <div className="tape-run" aria-hidden="true">
          {items}
        </div>
      </div>
    </div>
  );
}
