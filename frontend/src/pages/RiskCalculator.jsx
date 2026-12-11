import React, { useState } from "react";
import { api } from "../api.js";
import { usePolling } from "../usePolling.js";
import { Card, Stat, money, px } from "../ui.jsx";

export default function RiskCalculatorPage({ showToast }) {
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
      <Card title="Risk Management Calculator" wide>
        <div className="form-grid">
          <label>Account Balance (USDT)
            <input type="number" value={balance} onChange={(e) => setBalance(Number(e.target.value))} min="10" step="any" />
          </label>
          <label>Risk per Trade (%)
            <input type="number" value={riskPercent} onChange={(e) => setRiskPercent(Number(e.target.value))} min="0.1" max="10" step="0.1" />
          </label>
          <label>Stop Loss (%)
            <input type="number" value={stopLossPercent} onChange={(e) => setStopLossPercent(Number(e.target.value))} min="0.5" max="50" step="0.5" />
          </label>
          <label>Leverage (x)
            <input type="number" value={leverage} onChange={(e) => setLeverage(Number(e.target.value))} min="1" max="100" step="1" />
          </label>
          <label>Symbol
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
          <Stat label="Current Price" value={px(price)} />
          <Stat label="Position Size (USDT)" value={money(positionSizeUSD)} />
          <Stat label="Position Size (Coins)" value={positionSizeCoins.toFixed(6)} />
          <Stat label="With Leverage" value={`${positionSizeWithLeverage.toFixed(6)} coins (${leverage}x)`} />
          <Stat label="Stop Loss Price" value={px(stopLossPrice)} />
          <Stat label="Max Loss" value={money(maxLoss)} className="down" />
          <Stat label="Risk Amount" value={money(riskAmount)} />
          <Stat label="Break Even" value={px(breakEvenPrice)} />
          <Stat label="Liquidation Price" value={px(liquidationPrice)} className="down" />
        </div>
        
        <div style={{ marginTop: "16px", padding: "16px", background: "var(--panel2)", borderRadius: "8px" }}>
          <h4>Risk Assessment</h4>
          <p className="muted small">
            {maxLoss / balance > 0.02 ? (
              <span className="down">⚠️ High Risk: Position loss exceeds 2% of balance</span>
            ) : maxLoss / balance > 0.01 ? (
              <span>⚡ Moderate Risk: Position loss is 1-2% of balance</span>
            ) : (
              <span className="up">✓ Conservative Risk: Position loss under 1% of balance</span>
            )}
          </p>
          <p className="muted small">
            {leverage > 10 ? (
              <span className="down">⚠️ Very High Leverage: {leverage}x - High liquidation risk</span>
            ) : leverage > 5 ? (
              <span>⚡ High Leverage: {leverage}x - Moderate liquidation risk</span>
            ) : (
              <span className="up">✓ Conservative Leverage: {leverage}x - Low liquidation risk</span>
            )}
          </p>
        </div>
      </Card>
      
      <Card title="Position Sizing Guidelines" wide>
        <div className="cards">
          <article className="mini">
            <h3>Conservative</h3>
            <p className="muted">Risk: 0.5-1% per trade</p>
            <p className="muted">Leverage: 1-3x</p>
            <p className="muted">Stop Loss: 3-5%</p>
            <p className="muted small">Best for beginners and risk-averse traders</p>
          </article>
          <article className="mini">
            <h3>Moderate</h3>
            <p className="muted">Risk: 1-2% per trade</p>
            <p className="muted">Leverage: 3-5x</p>
            <p className="muted">Stop Loss: 5-8%</p>
            <p className="muted small">Balanced approach for experienced traders</p>
          </article>
          <article className="mini">
            <h3>Aggressive</h3>
            <p className="muted">Risk: 2-5% per trade</p>
            <p className="muted">Leverage: 5-10x</p>
            <p className="muted">Stop Loss: 8-15%</p>
            <p className="muted small">High risk, high reward - for advanced traders only</p>
          </article>
        </div>
      </Card>
    </div>
  );
}
