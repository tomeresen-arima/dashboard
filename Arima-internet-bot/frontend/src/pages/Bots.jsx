import React from "react";
import { usePolling } from "../usePolling.js";
import { coin, time } from "../format.js";

export default function BotsPage() {
  const { data: bots } = usePolling("/bots", 60000);
  const { data: signals } = usePolling("/bots/my-signals", 6000);
  const { data: settings } = usePolling("/settings", 30000);

  return (
    <div className="dash">
      <div className="page-head">
        <div>
          <h1>Bots</h1>
          <p className="muted">Choose your active bot in Settings.</p>
        </div>
      </div>

      <div className="grid">
        <section className="card span2">
          <h2>Available bots</h2>
          {bots ? (
            <div className="bot-cards">
              {bots.map((b) => {
                const active = settings?.active_bot === b.id;
                return (
                  <article className={`bot-card ${active ? "active" : ""}`} key={b.id}>
                    <div className="row between">
                      <h3>{b.name}</h3>
                      {active && <span className="tier pro">Active</span>}
                    </div>
                    <p className="muted">{b.description}</p>
                    <ul className="chips" aria-label="Watched coins">
                      {b.symbols.map((s) => (
                        <li key={s}>{coin(s)}</li>
                      ))}
                    </ul>
                  </article>
                );
              })}
            </div>
          ) : (
            <p className="muted">Loading…</p>
          )}
        </section>

        <section className="card span2">
          <h2>My signals</h2>
          {signals?.length ? (
            <ul className="feed">
              {[...signals].reverse().map((s) => (
                <li key={`${s.symbol}-${s.timestamp}`}>
                  <span className={`pill ${s.side}`}>{s.side}</span>
                  <span className="strong">{coin(s.symbol)}</span>
                  <span className="muted grow">{s.reason}</span>
                  <span className="muted small mono">{time(s.timestamp)}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">
              No signals yet. Your active bot checks the market every 15 seconds.
            </p>
          )}
        </section>
      </div>
    </div>
  );
}
