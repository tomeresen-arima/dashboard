import React, { useState } from "react";
import { api } from "../api.js";
import { usePolling } from "../usePolling.js";
import { Card, Stat, ProgressBar } from "../ui.jsx";

export default function FeatureImportancePage({ showToast }) {
  const { data: mlMetrics } = usePolling("/bots/ml-metrics", 10000);
  
  const mockFeatures = [
    { name: "RSI (2-period)", importance: 0.25, trend: "stable" },
    { name: "Price vs MA50", importance: 0.22, trend: "up" },
    { name: "Volume Spike", importance: 0.18, trend: "down" },
    { name: "ATR Volatility", importance: 0.15, trend: "stable" },
    { name: "MACD Signal", importance: 0.12, trend: "up" },
    { name: "Bollinger Position", importance: 0.08, trend: "down" },
  ];

  return (
    <div className="grid">
      <Card title="Feature Importance" wide>
        <p className="muted small">Features ranked by contribution to model predictions</p>
        <div style={{ marginTop: "16px" }}>
          {mockFeatures.map((feature, i) => (
            <div key={i} style={{ marginBottom: "12px" }}>
              <div style={{ display: "flex", justifyContent: "space-between", marginBottom: "4px" }}>
                <span>{feature.name}</span>
                <span className="muted small">{(feature.importance * 100).toFixed(1)}%</span>
              </div>
              <ProgressBar 
                value={feature.importance} 
                max={0.3} 
                color={feature.trend === "up" ? "var(--up)" : feature.trend === "down" ? "var(--down)" : "var(--accent)"} 
              />
            </div>
          ))}
        </div>
      </Card>

      <Card title="Prediction Confidence" wide>
        <div className="stats">
          <Stat label="Avg Confidence" value="67.3%" />
          <Stat label="High Confidence (>80%)" value="34%" />
          <Stat label="Low Confidence (<50%)" value="18%" />
          <Stat label="Calibration Error" value="2.1%" />
        </div>
        <div style={{ marginTop: "16px" }}>
          <h4>Confidence Distribution</h4>
          <div style={{ display: "flex", gap: "8px", marginTop: "8px" }}>
            <div style={{ flex: 1, height: "30px", background: "var(--up)", borderRadius: "4px", position: "relative" }}>
              <span style={{ position: "absolute", left: "4px", top: "4px", fontSize: "10px", color: "white" }}>High 34%</span>
            </div>
            <div style={{ flex: 1, height: "30px", background: "var(--accent)", borderRadius: "4px", position: "relative" }}>
              <span style={{ position: "absolute", left: "4px", top: "4px", fontSize: "10px", color: "white" }}>Med 48%</span>
            </div>
            <div style={{ flex: 1, height: "30px", background: "var(--down)", borderRadius: "4px", position: "relative" }}>
              <span style={{ position: "absolute", left: "4px", top: "4px", fontSize: "10px", color: "white" }}>Low 18%</span>
            </div>
          </div>
        </div>
      </Card>

      <Card title="Model Performance Over Time" wide>
        <p className="muted small">Rolling 30-day performance metrics</p>
        <div className="cards">
          <article className="mini">
            <h3>Last 7 Days</h3>
            <Stat label="Accuracy" value="68.2%" className="up" />
            <Stat label="Sharpe" value="1.45" />
          </article>
          <article className="mini">
            <h3>Last 30 Days</h3>
            <Stat label="Accuracy" value="65.8%" className="up" />
            <Stat label="Sharpe" value="1.32" />
          </article>
          <article className="mini">
            <h3>Last 90 Days</h3>
            <Stat label="Accuracy" value="62.4%" className="down" />
            <Stat label="Sharpe" value="1.18" />
          </article>
        </div>
      </Card>

      <Card title="Hyperparameter Suggestions" wide>
        <div className="cards">
          <article className="mini">
            <h3>Learning Rate</h3>
            <p className="muted">Current: 0.01</p>
            <p className="up small">Suggested: 0.005</p>
            <p className="muted small">Better convergence on recent data</p>
          </article>
          <article className="mini">
            <h3>Tree Depth</h3>
            <p className="muted">Current: 6</p>
            <p className="up small">Suggested: 8</p>
            <p className="muted small">Capture more complex patterns</p>
          </article>
          <article className="mini">
            <h3>Ensemble Weight</h3>
            <p className="muted">Current: Equal</p>
            <p className="up small">Suggested: Performance-based</p>
            <p className="muted small">Auto-adjust based on recent accuracy</p>
          </article>
        </div>
      </Card>
    </div>
  );
}
