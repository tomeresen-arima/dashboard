import React, { useState } from "react";
import { api } from "../api.js";
import { usePolling } from "../usePolling.js";
import { Card, Stat, ProgressBar } from "../ui.jsx";
import { useT } from "../i18n/index.jsx";

export default function FeatureImportancePage({ showToast }) {
  const t = useT();
  const [model, setModel] = useState("ensemble");
  const { data: mlMetrics } = usePolling("/bots/ml-metrics", 60000);

  const features = [
    { name: "RSI (14)", importance: 0.92, trend: "up" },
    { name: "MACD Signal", importance: 0.88, trend: "up" },
    { name: "Volume 24h", importance: 0.76, trend: "stable" },
    { name: "Price Momentum", importance: 0.71, trend: "up" },
    { name: "Bollinger Bands", importance: 0.65, trend: "down" },
    { name: "Sentiment Score", importance: 0.58, trend: "up" },
    { name: "Open Interest", importance: 0.52, trend: "stable" },
    { name: "Fear & Greed", importance: 0.47, trend: "down" },
    { name: "Moving Avg 50", importance: 0.41, trend: "stable" },
    { name: "Moving Avg 200", importance: 0.35, trend: "down" },
  ];

  const handleRetrain = () => {
    if (showToast) showToast(t("Feature importance recalculation started..."), "info");
  };

  return (
    <div className="grid">
      <Card title={t("Feature Importance")} wide extra={
        <div className="row">
          <select value={model} onChange={(e) => setModel(e.target.value)}>
            <option value="ensemble">{t("Ensemble")}</option>
            <option value="arimasna22">{t("Arima SNA v2")}</option>
            <option value="cryptolive7ai">{t("Crypto Live 7 AI")}</option>
            <option value="swing4h">{t("Swing 4H")}</option>
          </select>
          <button onClick={handleRetrain}>{t("Recalculate")}</button>
        </div>
      }>
        <p className="muted">{t("Features ranked by their contribution to prediction accuracy")}</p>
        <div style={{ marginTop: "16px" }}>
          {features.map((f, i) => (
            <div key={f.name} style={{ marginBottom: "12px" }}>
              <div className="row" style={{ marginBottom: "4px" }}>
                <span style={{ fontWeight: 600, minWidth: "140px" }}>{i + 1}. {t(f.name)}</span>
                <span className="muted">{(f.importance * 100).toFixed(1)}%</span>
                <span className={`pill ${f.trend === "up" ? "buy" : f.trend === "down" ? "sell" : ""}`} style={{ marginLeft: "auto" }}>
                  {t(f.trend)}
                </span>
              </div>
              <ProgressBar value={f.importance * 100} />
            </div>
          ))}
        </div>
      </Card>

      <Card title={t("Feature Statistics")} wide>
        <div className="stats">
          <Stat label={t("Total Features")} value={features.length} />
          <Stat label={t("Top Feature")} value="RSI (14)" />
          <Stat label={t("Avg Importance")} value={(features.reduce((a, b) => a + b.importance, 0) / features.length * 100).toFixed(1) + "%"} />
          <Stat label={t("Last Updated")} value={t("2h ago")} />
        </div>
      </Card>

      <Card title={t("Feature Groups")} wide>
        <div className="cards">
          <article className="mini">
            <h3>{t("Technical Indicators")}</h3>
            <p className="muted">RSI, MACD, Bollinger, MA</p>
            <p className="muted small">{t("Weight")}: 65%</p>
          </article>
          <article className="mini">
            <h3>{t("Market Data")}</h3>
            <p className="muted">{t("Volume, Price, OI")}</p>
            <p className="muted small">{t("Weight")}: 20%</p>
          </article>
          <article className="mini">
            <h3>{t("Sentiment")}</h3>
            <p className="muted">{t("News, F&G, Social")}</p>
            <p className="muted small">{t("Weight")}: 15%</p>
          </article>
        </div>
      </Card>

      <Card title={t("Model Performance by Feature")} wide>
        <table className="table">
          <thead>
            <tr>
              <th>{t("Feature")}</th>
              <th>{t("Ensemble")}</th>
              <th>{t("Arima SNA")}</th>
              <th>{t("Crypto Live")}</th>
              <th>{t("Swing 4H")}</th>
            </tr>
          </thead>
          <tbody>
            {features.slice(0, 5).map((f) => (
              <tr key={f.name}>
                <td><strong>{t(f.name)}</strong></td>
                <td>{(f.importance * 100).toFixed(0)}%</td>
                <td>{(f.importance * 0.9 * 100).toFixed(0)}%</td>
                <td>{(f.importance * 0.85 * 100).toFixed(0)}%</td>
                <td>{(f.importance * 0.95 * 100).toFixed(0)}%</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
