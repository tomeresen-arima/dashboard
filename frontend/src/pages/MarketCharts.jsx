import React, { useState } from "react";
import { api } from "../api.js";
import { usePolling } from "../usePolling.js";
import { Card, CandlestickChart, DrawdownChart, Stat, coin, money, pct } from "../ui.jsx";

export default function MarketChartsPage({ showToast }) {
  const [symbol, setSymbol] = useState("BTC/USDT");
  const [timeframe, setTimeframe] = useState("1d");
  const [limit, setLimit] = useState(50);
  const [exportDays, setExportDays] = useState(30);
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

  const handleExport = async () => {
    try {
      const result = await api(`/market/export/historical?symbol=${symbol}&timeframe=${timeframe}&days=${exportDays}`);
      const blob = new Blob([result.data], { type: "text/csv" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = result.filename;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
      if (showToast) showToast(`Exported ${result.count} candles to ${result.filename}`, "success");
    } catch (e) {
      if (showToast) showToast(e.message, "error");
    }
  };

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
            <option value="DOGE/USDT">DOGE</option>
          </select>
          <select value={timeframe} onChange={(e) => setTimeframe(e.target.value)}>
            <option value="15m">15M</option>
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
            <option value="500">500</option>
          </select>
          <button className="linklike" onClick={handleExport}>Export CSV</button>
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

      <Card title="Export Historical Data" wide>
        <div className="form-grid">
          <label>Timeframe
            <select value={timeframe} onChange={(e) => setTimeframe(e.target.value)}>
              <option value="15m">15 Minutes</option>
              <option value="1h">1 Hour</option>
              <option value="4h">4 Hours</option>
              <option value="1d">1 Day</option>
              <option value="1w">1 Week</option>
            </select>
          </label>
          <label>Days to Export
            <input type="number" value={exportDays} onChange={(e) => setExportDays(Number(e.target.value))} min="1" max="365" />
          </label>
        </div>
        <button onClick={handleExport}>Download CSV</button>
        <p className="muted small">Exports OHLCV data for backtesting and analysis</p>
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
