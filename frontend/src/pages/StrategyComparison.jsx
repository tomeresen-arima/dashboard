import React, { useState } from "react";
import { api } from "../api.js";
import { usePolling } from "../usePolling.js";
import { Card, Stat, money, pct } from "../ui.jsx";
import { useT } from "../i18n/index.jsx";

export default function StrategyComparisonPage({ showToast }) {
  const t = useT();
  const [timeframe, setTimeframe] = useState("30d");
  const { data: mlMetrics } = usePolling("/bots/ml-metrics", 60000);

  const strategies = [
    {
      id: "arimasna22",
      name: "Arima SNA v2",
      type: "Trend Following",
      returns: 12.5,
      sharpe: 1.8,
      maxDrawdown: -8.2,
      winRate: 58,
      trades: 245,
    },
    {
      id: "cryptolive7ai",
      name: "Crypto Live 7 AI",
      type: "Mean Reversion",
      returns: 8.3,
      sharpe: 1.4,
      maxDrawdown: -5.6,
      winRate: 62,
      trades: 189,
    },
    {
      id: "swing4h",
      name: "Swing 4H",
      type: "Swing Trading",
      returns: 15.2,
      sharpe: 2.1,
      maxDrawdown: -11.4,
      winRate: 52,
      trades: 78,
    },
  ];

  const handleCompare = () => {
    if (showToast) showToast(t("Running backtest comparison..."), "info");
  };

  return (
    <div className="grid">
      <Card title={t("Strategy Comparison")} wide extra={
        <div className="row">
          <select value={timeframe} onChange={(e) => setTimeframe(e.target.value)}>
            <option value="7d">{t("7 Days")}</option>
            <option value="30d">{t("30 Days")}</option>
            <option value="90d">{t("90 Days")}</option>
            <option value="1y">{t("1 Year")}</option>
          </select>
          <button onClick={handleCompare}>{t("Run Comparison")}</button>
        </div>
      }>
        <table className="table">
          <thead>
            <tr>
              <th>{t("Strategy")}</th>
              <th>{t("Type")}</th>
              <th>{t("Returns")}</th>
              <th>Sharpe</th>
              <th>{t("Max DD")}</th>
              <th>{t("Win Rate")}</th>
              <th>{t("Trades")}</th>
            </tr>
          </thead>
          <tbody>
            {strategies.map((s) => (
              <tr key={s.id}>
                <td><strong>{s.name}</strong></td>
                <td className="muted">{t(s.type)}</td>
                <td className={s.returns >= 0 ? "up" : "down"}>{pct(s.returns / 100)}</td>
                <td>{s.sharpe.toFixed(2)}</td>
                <td className="down">{pct(s.maxDrawdown / 100)}</td>
                <td>{s.winRate}%</td>
                <td>{s.trades}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>

      <Card title={t("Performance Metrics")} wide>
        <div className="stats">
          <Stat label={t("Best Strategy")} value="Swing 4H" />
          <Stat label={t("Best Returns")} value={pct(0.152)} />
          <Stat label={t("Best Sharpe")} value="2.1" />
          <Stat label={t("Best Win Rate")} value="62%" />
        </div>
      </Card>

      <Card title={t("Risk-Adjusted Returns")} wide>
        <div className="cards">
          {strategies.map((s) => (
            <article className="mini" key={s.id}>
              <h3>{s.name}</h3>
              <p className="muted">{t("Returns")}: <span className={s.returns >= 0 ? "up" : "down"}>{pct(s.returns / 100)}</span></p>
              <p className="muted">Sharpe: {s.sharpe.toFixed(2)}</p>
              <p className="muted small">{t(s.type)}</p>
            </article>
          ))}
        </div>
      </Card>

      <Card title={t("ML Ensemble Performance")} wide>
        {mlMetrics ? (
          <div className="stats">
            <Stat label={t("Ensemble Accuracy")} value={(((mlMetrics.ensemble?.accuracy ?? 0) * 100).toFixed(1)) + "%"} />
            <Stat label={t("Total Predictions")} value={mlMetrics.ensemble?.total_predictions ?? 0} />
            <Stat label={t("Current Regime")} value={mlMetrics.ensemble?.current_regime ?? "—"} />
            <Stat label={t("Models Active")} value={mlMetrics.model_rankings?.length || 0} />
          </div>
        ) : (
          <p className="muted">{t("Loading ML metrics...")}</p>
        )}
      </Card>
    </div>
  );
}
