"""Advanced portfolio analytics: Sharpe ratio, Sortino, alpha/beta, rolling metrics."""
from __future__ import annotations

import math
from datetime import datetime, timezone, timedelta

from sqlalchemy import select

from database import Trade


class PortfolioAnalytics:
    """Computes advanced risk-adjusted performance metrics."""

    def __init__(self, trades: list[Trade], initial_equity: float = 1000.0):
        self.trades = sorted(
            [t for t in trades if t.status == "closed" and t.closed_at],
            key=lambda t: t.closed_at,
        )
        self.initial_equity = initial_equity

    def _equity_curve(self) -> list[tuple[datetime, float]]:
        """Build equity curve from closed trades."""
        equity = self.initial_equity
        curve = []
        for t in self.trades:
            equity += t.pnl
            curve.append((t.closed_at, equity))
        return curve

    def sharpe_ratio(self, risk_free_rate: float = 0.02) -> float:
        """Annualized Sharpe ratio."""
        if len(self.trades) < 2:
            return 0.0

        # Daily returns from equity curve
        curve = self._equity_curve()
        if len(curve) < 2:
            return 0.0

        returns = []
        for i in range(1, len(curve)):
            prev_eq = curve[i - 1][1]
            curr_eq = curve[i][1]
            if prev_eq > 0:
                returns.append((curr_eq - prev_eq) / prev_eq)

        if len(returns) < 2:
            return 0.0

        mean_return = sum(returns) / len(returns)
        variance = sum((r - mean_return) ** 2 for r in returns) / (len(returns) - 1)
        std = math.sqrt(variance) if variance > 0 else 0

        if std == 0:
            return 0.0

        # Annualize (assuming ~252 trading days, but trades are irregular)
        # Use sqrt of trades per year approximation
        annualized_mean = mean_return * 252
        annualized_std = std * math.sqrt(252)
        excess_return = annualized_mean - risk_free_rate

        return excess_return / annualized_std if annualized_std > 0 else 0.0

    def sortino_ratio(self, risk_free_rate: float = 0.02, target_return: float = 0.0) -> float:
        """Sortino ratio - penalizes downside volatility only."""
        if len(self.trades) < 2:
            return 0.0

        curve = self._equity_curve()
        if len(curve) < 2:
            return 0.0

        returns = []
        for i in range(1, len(curve)):
            prev_eq = curve[i - 1][1]
            curr_eq = curve[i][1]
            if prev_eq > 0:
                returns.append((curr_eq - prev_eq) / prev_eq)

        if not returns:
            return 0.0

        mean_return = sum(returns) / len(returns)
        downside_returns = [min(0, r - target_return) for r in returns]
        downside_variance = sum(r ** 2 for r in downside_returns) / len(returns)
        downside_std = math.sqrt(downside_variance)

        if downside_std == 0:
            return 0.0

        excess_return = (mean_return * 252) - risk_free_rate
        annualized_downside = downside_std * math.sqrt(252)

        return excess_return / annualized_downside if annualized_downside > 0 else 0.0

    def calmar_ratio(self) -> float:
        """Calmar ratio = annualized return / max drawdown."""
        if not self.trades:
            return 0.0

        curve = self._equity_curve()
        if not curve:
            return 0.0

        # Total return
        final_equity = curve[-1][1]
        total_return = (final_equity - self.initial_equity) / self.initial_equity

        # Years elapsed
        if len(curve) >= 1:
            start = curve[0][0]
            end = curve[-1][0]
            years = max(0.01, (end - start).days / 365.0)
        else:
            years = 1.0

        annualized_return = (1 + total_return) ** (1 / years) - 1 if years > 0 else 0

        # Max drawdown
        peak = self.initial_equity
        max_dd = 0.0
        for _, eq in curve:
            peak = max(peak, eq)
            dd = (peak - eq) / peak if peak > 0 else 0
            max_dd = max(max_dd, dd)

        return annualized_return / max_dd if max_dd > 0 else 0.0

    def alpha_beta(self, benchmark_returns: list[float] | None = None) -> dict:
        """Calculate alpha and beta vs benchmark (BTC by default)."""
        if len(self.trades) < 10:
            return {"alpha": 0.0, "beta": 0.0, "correlation": 0.0}

        curve = self._equity_curve()
        if len(curve) < 10:
            return {"alpha": 0.0, "beta": 0.0, "correlation": 0.0}

        # Portfolio returns
        portfolio_returns = []
        for i in range(1, len(curve)):
            prev_eq = curve[i - 1][1]
            curr_eq = curve[i][1]
            if prev_eq > 0:
                portfolio_returns.append((curr_eq - prev_eq) / prev_eq)

        # If no benchmark provided, use market average (0 beta assumption)
        if not benchmark_returns or len(benchmark_returns) != len(portfolio_returns):
            return {"alpha": 0.0, "beta": 1.0, "correlation": 0.0}

        # Beta = Cov(portfolio, benchmark) / Var(benchmark)
        n = len(portfolio_returns)
        mean_p = sum(portfolio_returns) / n
        mean_b = sum(benchmark_returns) / n

        cov = sum((portfolio_returns[i] - mean_p) * (benchmark_returns[i] - mean_b) for i in range(n)) / (n - 1)
        var_b = sum((r - mean_b) ** 2 for r in benchmark_returns) / (n - 1)

        beta = cov / var_b if var_b > 0 else 0.0
        alpha = mean_p - beta * mean_b

        # Correlation
        std_p = math.sqrt(sum((r - mean_p) ** 2 for r in portfolio_returns) / (n - 1)) if n > 1 else 0
        std_b = math.sqrt(var_b) if var_b > 0 else 0
        correlation = cov / (std_p * std_b) if std_p > 0 and std_b > 0 else 0.0

        return {
            "alpha": round(alpha * 252 * 100, 2),  # annualized %
            "beta": round(beta, 3),
            "correlation": round(correlation, 3),
        }

    def rolling_metrics(self, window: int = 30) -> list[dict]:
        """Compute rolling Sharpe ratio and volatility."""
        if len(self.trades) < window:
            return []

        curve = self._equity_curve()
        results = []

        for i in range(window, len(curve) + 1):
            window_curve = curve[i - window : i]
            if len(window_curve) < 2:
                continue

            returns = []
            for j in range(1, len(window_curve)):
                prev = window_curve[j - 1][1]
                curr = window_curve[j][1]
                if prev > 0:
                    returns.append((curr - prev) / prev)

            if len(returns) < 2:
                continue

            mean_r = sum(returns) / len(returns)
            var = sum((r - mean_r) ** 2 for r in returns) / (len(returns) - 1)
            std = math.sqrt(var) if var > 0 else 0

            sharpe = (mean_r * 252) / (std * math.sqrt(252)) if std > 0 else 0
            volatility = std * math.sqrt(252) * 100

            results.append({
                "date": window_curve[-1][0].isoformat(),
                "sharpe": round(sharpe, 3),
                "volatility_pct": round(volatility, 2),
                "equity": round(window_curve[-1][1], 2),
            })

        return results

    def get_full_analytics(self, benchmark_returns: list[float] | None = None) -> dict:
        """Get complete analytics package."""
        curve = self._equity_curve()
        final_equity = curve[-1][1] if curve else self.initial_equity

        return {
            "sharpe_ratio": round(self.sharpe_ratio(), 3),
            "sortino_ratio": round(self.sortino_ratio(), 3),
            "calmar_ratio": round(self.calmar_ratio(), 3),
            "alpha_beta": self.alpha_beta(benchmark_returns),
            "total_return_pct": round((final_equity - self.initial_equity) / self.initial_equity * 100, 2) if self.initial_equity else 0,
            "final_equity": round(final_equity, 2),
            "total_trades": len(self.trades),
            "rolling_metrics": self.rolling_metrics(30),
        }