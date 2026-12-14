import React, { useState } from "react";
import { api } from "../api.js";
import { usePolling } from "../usePolling.js";
import { Card, Stat, ProgressBar } from "../ui.jsx";
import { useT } from "../i18n/index.jsx";

export default function MLMetricsPage({ showToast }) {
  const t = useT();
  const { data: metrics, error, refresh } = usePolling("/bots/ml-metrics", 10000);
  const { data: regime } = usePolling("/bots/market-regime", 10000);
  const [msg, setMsg] = useState("");

  if (error) {
    return (
      <div className="grid">
        <Card title="ML Metrics" wide>
          <p className="error">{error}</p>
          <p className="muted small">{t("ML ensemble may not be initialized. Configure ML models in backend to enable this feature.")}</p>
        </Card>
      </div>
    );
  }

  if (!metrics) {
    return <p className="muted">{t("Loading ML metrics…")}</p>;
  }

  const ensemble = metrics.ensemble || {};
  const bestModel = metrics.best_model;
  const rankings = metrics.model_rankings || [];

  const regimeColors = {
    "bullish_strong": "var(--up)",
    "bullish_moderate": "#4caf50",
    "neutral": "var(--muted)",
    "bearish_moderate": "#ff9800",
    "bearish_strong": "var(--down)",
    "high_volatility": "#9c27b0",
    "neutral_range": "#607d8b",
  };

  const regimeDescriptions = {
    "bullish_strong": t("Strong upward trend - Increased position sizes"),
    "bullish_moderate": t("Moderate upward trend - Slightly larger positions"),
    "neutral": t("Neutral market - Standard position sizing"),
    "bearish_moderate": t("Moderate downward trend - Reduced positions"),
    "bearish_strong": t("Strong downward trend - Minimal positions"),
    "high_volatility": t("High volatility - Conservative trading"),
    "neutral_range": t("Ranging market - Standard position sizing"),
  };

  return (
    <div className="grid">
      {/* Market Regime */}
      <Card title={t("Market Regime")} wide>
        {regime && (
          <div style={{ display: "flex", alignItems: "center", gap: "16px", marginBottom: "16px" }}>
            <div style={{ 
              padding: "12px 24px", 
              borderRadius: "8px", 
              background: regimeColors[regime.current_regime] || "var(--panel2)",
              color: "white",
              fontWeight: "600",
              fontSize: "18px",
            }}>
              {t(regime.current_regime.replace("_", " ").toUpperCase())}
            </div>
            <div>
              <p className="muted">{regimeDescriptions[regime.current_regime] || t("No description")}</p>
              <p className="muted small">{t("Regime changes:")} {regime.regime_changes}</p>
            </div>
          </div>
        )}
        <Stat 
          label={t("Regime Detection")} 
          value={ensemble.enable_regime_detection ? t("Enabled") : t("Disabled")}
        />
      </Card>

      {/* Ensemble Overview */}
      <Card title={t("Ensemble Performance")} wide>
        <div className="stats">
          <Stat label={t("Accuracy")} value={`${(ensemble.accuracy * 100).toFixed(1)}%`} />
          <Stat label={t("Total Predictions")} value={ensemble.total_predictions} />
          <Stat label={t("Max Drawdown")} value={ensemble.max_drawdown} />
          <Stat label={t("Current Regime")} value={t(ensemble.current_regime)} />
        </div>
        {ensemble.calibrator && (
          <div style={{ marginTop: "16px" }}>
            <p className="muted small">{t("Calibrator samples:")} {ensemble.calibrator.samples}</p>
            <ProgressBar value={ensemble.calibrator.samples} max={1000} label={t("Calibration Progress")} />
          </div>
        )}
      </Card>

      {/* Best Model */}
      {bestModel && (
        <Card title={t("Best Performing Model")} wide>
          <h3 style={{ color: "var(--accent)", marginBottom: "12px" }}>{bestModel[0]}</h3>
          <div className="stats">
            <Stat label={t("Accuracy")} value={`${(bestModel[1].accuracy * 100).toFixed(1)}%`} />
            <Stat label={t("Sharpe Ratio")} value={bestModel[1].sharpe_ratio.toFixed(2)} />
            <Stat label={t("Max Drawdown")} value={bestModel[1].max_drawdown} />
            <Stat label={t("Profit Factor")} value={bestModel[1].profit_factor.toFixed(2)} />
            <Stat label={t("Win Streak")} value={bestModel[1].win_streak} />
            <Stat label={t("Loss Streak")} value={bestModel[1].loss_streak} />
            <Stat label={t("Samples")} value={bestModel[1].samples} />
          </div>
        </Card>
      )}

      {/* Model Rankings */}
      <Card title={t("Model Rankings")} wide>
        {rankings.length > 0 ? (
          <table className="table">
            <thead>
              <tr>
                <th>{t("Rank")}</th>
                <th>{t("Model")}</th>
                <th>{t("Accuracy")}</th>
                <th>{t("Sharpe")}</th>
                <th>{t("Drawdown")}</th>
                <th>{t("Profit Factor")}</th>
                <th>{t("Samples")}</th>
                <th>{t("Score")}</th>
              </tr>
            </thead>
            <tbody>
              {rankings.map((m, i) => (
                <tr key={m.name} style={i === 0 ? { background: "rgba(22,199,132,0.1)" } : {}}>
                  <td>{i + 1}</td>
                  <td><strong>{m.name}</strong></td>
                  <td>{(m.accuracy * 100).toFixed(1)}%</td>
                  <td>{m.sharpe_ratio.toFixed(2)}</td>
                  <td>{m.max_drawdown.toFixed(1)}</td>
                  <td>{m.profit_factor.toFixed(2)}</td>
                  <td>{m.samples}</td>
                  <td className="up">{m.combined_score.toFixed(2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p className="empty">{t("No model rankings available yet. Models need more data.")}</p>
        )}
      </Card>

      {/* Individual Model Metrics */}
      <Card title={t("Individual Model Metrics")} wide>
        {Object.keys(ensemble.models || {}).length > 0 ? (
          <div className="cards">
            {Object.entries(ensemble.models).map(([name, m]) => (
              <article className="mini" key={name}>
                <h3>{name}</h3>
                <p className="muted small">{t("Accuracy:")} {(m.accuracy * 100).toFixed(1)}%</p>
                <p className="muted small">Logloss: {m.logloss.toFixed(4)}</p>
                <p className="muted small">{t("Samples:")} {m.samples}</p>
                <p className="muted small">{t("Sharpe:")} {m.sharpe_ratio.toFixed(2)}</p>
                <p className="muted small">{t("Max DD:")} {m.max_drawdown.toFixed(1)}</p>
              </article>
            ))}
          </div>
        ) : (
          <p className="empty">{t("No model metrics available.")}</p>
        )}
      </Card>

      {/* Dynamic Weighting Status */}
      <Card title={t("Dynamic Weighting")} wide>
        <Stat 
          label={t("Status")} 
          value={ensemble.enable_dynamic_weighting ? t("Enabled") : t("Disabled")}
        />
        {ensemble.enable_dynamic_weighting && (
          <p className="muted small">
            {t("Model weights automatically adjust based on recent performance metrics including accuracy, Sharpe ratio, and drawdown.")}
          </p>
        )}
      </Card>
    </div>
  );
}
