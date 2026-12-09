import React from "react";
import { Link } from "react-router-dom";
import { usePolling } from "../usePolling.js";
import { Card, coin, when } from "../ui.jsx";

export default function BotsPage({ authed, showToast }) {
  const { data: bots } = usePolling("/bots", 60000);
  const { data: signals } = usePolling(authed ? "/bots/my-signals" : "/bots/signals", 8000);

  return (
    <div className="grid">
      <Card title="Strategies" wide extra={<Link to="/backtest">Backtest them</Link>}>
        <div className="cards">
          {(bots || []).map((b) => (
            <article className="mini" key={b.id}>
              <h3>{b.name}</h3>
              <p className="muted">{b.description}</p>
              <p className="small">{b.timeframe} candles · stop {b.params.stop_atr}× ATR
                {b.params.take_atr ? ` · target ${b.params.take_atr}× ATR` : ""}</p>
            </article>
          ))}
        </div>
      </Card>
      <Card title={authed ? "My signals" : "Live signals"} wide>
        {signals?.length ? (
          <ul className="list">
            {signals.map((s, i) => (
              <li key={i}>
                <span className={`pill ${s.side}`}>{s.side}</span><b>{coin(s.symbol)}</b>
                <span className="muted grow">{s.reason}</span><span className="muted">{when(s.timestamp)}</span>
              </li>
            ))}
          </ul>
        ) : <p className="empty">{authed ? "No signals yet. They appear when a candle closes with a setup." : "No live signals yet."}</p>}
      </Card>
    </div>
  );
}
