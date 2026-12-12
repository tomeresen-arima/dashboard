import React, { useState } from "react";
import { api } from "../api.js";
import { usePolling } from "../usePolling.js";
import { Card, CandlestickChart, DrawdownChart, Stat, coin, money, pct } from "../ui.jsx";

export default function MarketChartsPage({ showToast }) {
  const [symbol, setSymbol] = useState("BTC/USDT");
  const [timeframe, setTimeframe] = useState("1d");
  const [limit, setLimit] = useState(50);
  const { data: candles, error, refresh } = usePolling(`/market/candles?symbol=${symbol}&timeframe=${timeframe}&limit=${limit}`, 30000);
  const { data: prices } = usePolling("/market/prices", 6000);

  const equityCurve = [
    [0, 1000],
    [1, 1050],
    [2, 1020],
    [3, 1100],
    [4, 1080],
    [5, 1150],
    [6, 1120],
    [7, 1200],
    [8, 1180],
    [9, 1250],
  ];

  return (
    <div className="grid">
      <Card title="Price Chart" wide extra={
        <div className="row">
          <select value={symbol} onChange={(e) => setSymbol(e.target.value)}>
            <option value="BTC/USDT">BTC</option>
            <option value="ETH/USDT">ETH</option>
            <option value="SOL/USDT">SOL</option>
            <option value="BNB/USDT">BNB</option>
            <option value="XRP/USDT">XRP</option>
          </select>
          <select value={timeframe} onChange={(e) => setTimeframe(e.target.value)}>
            <option value="1h">1H</option>
            <option value="4h">4H</option>
            <option value="1d">1D</option>
            <option value="1w">1W</option>
          </select>
          <select value={limit} onChange={(e) => setLimit(Number(e.target.value))}>
            <option value="30">30</option>
            <option value="50">50</option>
            <option value="100">100</option>
            <option value="200">200</option>
          </select>
        </div>
      }>
        {error && <p className="error">{error}</p>}
        {candles?.candles ? (
          <CandlestickChart data={candles.candles} />
        ) : (
          <p className="muted">Loading candlestick data…</p>
        )}
      </Card>

      <Card title="Drawdown Chart" wide>
        <DrawdownChart equityCurve={equityCurve} />
      </Card>

      <Card title="Current Prices" wide>
        {prices?.length ? (
          <table className="table">
            <thead><tr><th>Coin</th><th>Price</th><th>24h Change</th></tr></thead>
            <tbody>
              {prices.map((p) => (
                <tr key={p.symbol}>
                  <td><b>{coin(p.symbol)}</b></td>
                  <td>{money(p.price)}</td>
                  <td className={p.change_24h >= 0 ? "up" : "down"}>{pct(p.change_24h / 100)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : <p className="muted">Loading prices…</p>}
      </Card>
    </div>
  );
}
