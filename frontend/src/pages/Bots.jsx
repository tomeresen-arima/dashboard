import React from "react";
import { usePolling } from "../usePolling.js";

export default function BotsPage() {
  const { data: bots } = usePolling("/bots", 60000);
  const { data: signals } = usePolling("/bots/my-signals", 6000);

  return (
    <div className="grid">
      <section className="card span2">
        <h2>Available Bots</h2>
        {bots ? (
          <div className="cards">
            {bots.map((b) => (
              <div className="mini card" key={b.id}>
                <h3>{b.name}</h3>
                <p className="muted">{b.description}</p>
                <p className="muted">
                  Symbols: {b.symbols.map((s) => s.replace("/USDT", "")).join(", ")}
                </p>
              </div>
            ))}
          </div>
        ) : (
          <p className="muted">Loading…</p>
        )}
      </section>

      <section className="card span2">
        <h2>My Signals</h2>
        {signals?.length ? (
          <ul className="list signals">
            {signals.map((s, i) => (
              <li key={i}>
                <span className={`pill ${s.side}`}>{s.side.toUpperCase()}</span>
                <span>{s.symbol.replace("/USDT", "")}</span>
                <span className="muted">{s.reason}</span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="muted">
            No signals yet. Pick a bot in Settings and enable auto-trade.
          </p>
        )}
      </section>
    </div>
  );
}