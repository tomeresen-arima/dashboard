import React, { useState } from "react";
import { api } from "../api.js";
import { usePolling } from "../usePolling.js";
import { Card, Stat, money, px } from "../ui.jsx";
import { useT } from "../i18n/index.jsx";

export default function RiskCalculatorPage({ showToast }) {
  const t = useT();
  const { data: prices } = usePolling("/market/prices", 6000);
  const { data: settings } = usePolling("/settings", 30000);
  
  const [balance, setBalance] = useState(1000);
  const [riskPercent, setRiskPercent] = useState(1);
  const [stopLossPercent, setStopLossPercent] = useState(5);
  const [symbol, setSymbol] = useState("BTC/USDT");
  const [leverage, setLeverage] = useState(1);
  
  const price = prices?.find((p) => p.symbol === symbol)?.price || 0;
  
  // Position size calculation
  const riskAmount = (balance * riskPercent) / 100;
  const stopLossPrice = price * (1 - stopLossPercent / 100);
  const positionSizeUSD = riskAmount / (stopLossPercent / 100);
  const positionSizeCoins = positionSizeUSD / price;
  const positionSizeWithLeverage = positionSizeCoins * leverage;
  const liquidationPrice = price * (1 - (100 / leverage) / 100);
  
  // Risk metrics
  const maxLoss = positionSizeUSD * (stopLossPercent / 100);
  const breakEvenPrice = price * (1 + 0.001); // Assuming 0.1% fees
  
  return (
    <div className="grid">
      <Card title={t("Risk Management Calculator")} wide>
        <div className="form-grid">
          <label>{t("Account Balance (USDT)")}
            <input type="number" value={balance} onChange={(e) => setBalance(Number(e.target.value))} min="10" step="any" />
          </label>
          <label>{t("Risk per Trade (%)")}
            <input type="number" value={riskPercent} onChange={(e) => setRiskPercent(Number(e.target.value))} min="0.1" max="10" step="0.1" />
          </label>
          <label>{t("Stop Loss (%)")}
            <input type="number" value={stopLossPercent} onChange={(e) => setStopLossPercent(Number(e.target.value))} min="0.5" max="50" step="0.5" />
          </label>
          <label>{t("Leverage (x)")}
            <input type="number" value={leverage} onChange={(e) => setLeverage(Number(e.target.value))} min="1" max="100" step="1" />
          </label>
          <label>{t("Symbol")}
            <select value={symbol} onChange={(e) => setSymbol(e.target.value)}>
              <option value="BTC/USDT">BTC/USDT</option>
              <option value="ETH/USDT">ETH/USDT</option>
              <option value="SOL/USDT">SOL/USDT</option>
              <option value="BNB/USDT">BNB/USDT</option>
              <option value="XRP/USDT">XRP/USDT</option>
            </select>
          </label>
        </div>
        
        <div className="stats">
          <Stat label={t("Current Price")} value={px(price)} />
          <Stat label={t("Position Size (USDT)")} value={money(positionSizeUSD)} />
          <Stat label={t("Position Size (Coins)")} value={positionSizeCoins.toFixed(6)} />
          <Stat label={t("With Leverage")} value={`${positionSizeWithLeverage.toFixed(6)} ${t("coins")} (${leverage}x)`} />
          <Stat label={t("Stop Loss Price")} value={px(stopLossPrice)} />
          <Stat label={t("Max Loss")} value={money(maxLoss)} className="down" />
          <Stat label={t("Risk Amount")} value={money(riskAmount)} />
          <Stat label={t("Break Even")} value={px(breakEvenPrice)} />
          <Stat label={t("Liquidation Price")} value={px(liquidationPrice)} className="down" />
        </div>

        <div style={{ marginTop: "16px", padding: "16px", background: "var(--panel2)", borderRadius: "8px" }}>
          <h4>{t("Risk Assessment")}</h4>
          <p className="muted small">
            {maxLoss / balance > 0.02 ? (
              <span className="down">{t("⚠️ High Risk: Position loss exceeds 2% of balance")}</span>
            ) : maxLoss / balance > 0.01 ? (
              <span>{t("⚡ Moderate Risk: Position loss is 1-2% of balance")}</span>
            ) : (
              <span className="up">{t("✓ Conservative Risk: Position loss under 1% of balance")}</span>
            )}
          </p>
          <p className="muted small">
            {leverage > 10 ? (
              <span className="down">{t("⚠️ Very High Leverage: {{x}}x - High liquidation risk", { x: leverage })}</span>
            ) : leverage > 5 ? (
              <span>{t("⚡ High Leverage: {{x}}x - Moderate liquidation risk", { x: leverage })}</span>
            ) : (
              <span className="up">{t("✓ Conservative Leverage: {{x}}x - Low liquidation risk", { x: leverage })}</span>
            )}
          </p>
        </div>
      </Card>

      <Card title={t("Position Sizing Guidelines")} wide>
        <div className="cards">
          <article className="mini">
            <h3>{t("Conservative")}</h3>
            <p className="muted">{t("Risk")}: 0.5-1% {t("per trade")}</p>
            <p className="muted">{t("Leverage")}: 1-3x</p>
            <p className="muted">{t("Stop Loss")}: 3-5%</p>
            <p className="muted small">{t("Best for beginners and risk-averse traders")}</p>
          </article>
          <article className="mini">
            <h3>{t("Moderate")}</h3>
            <p className="muted">{t("Risk")}: 1-2% {t("per trade")}</p>
            <p className="muted">{t("Leverage")}: 3-5x</p>
            <p className="muted">{t("Stop Loss")}: 5-8%</p>
            <p className="muted small">{t("Balanced approach for experienced traders")}</p>
          </article>
          <article className="mini">
            <h3>{t("Aggressive")}</h3>
            <p className="muted">{t("Risk")}: 2-5% {t("per trade")}</p>
            <p className="muted">{t("Leverage")}: 5-10x</p>
            <p className="muted">{t("Stop Loss")}: 8-15%</p>
            <p className="muted small">{t("High risk, high reward - for advanced traders only")}</p>
          </article>
        </div>
      </Card>
    </div>
  );
}
