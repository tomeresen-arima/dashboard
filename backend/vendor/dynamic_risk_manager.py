# ===============================================
# DYNAMIC RISK MANAGEMENT SYSTEM
# ===============================================
# Advanced position sizing and risk control
# Kelly Criterion, volatility adjustment, correlation analysis
# ===============================================

import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Tuple
import logging

logger = logging.getLogger(__name__)

class DynamicRiskManager:
    """Advanced risk management with dynamic position sizing and correlation analysis"""

    def __init__(self, initial_capital: float = 100000, max_portfolio_risk: float = 0.05,
                 max_single_position_risk: float = 0.02, max_drawdown_limit: float = 0.15):
        self.initial_capital = initial_capital
        self.max_portfolio_risk = max_portfolio_risk  # Max 5% portfolio risk
        self.max_single_position_risk = max_single_position_risk  # Max 2% per position
        self.max_drawdown_limit = max_drawdown_limit  # Max 15% drawdown
        self.current_portfolio_risk = 0
        self.current_drawdown = 0
        self.positions = {}  # symbol -> position details

    def calculate_kelly_position_size(self, win_rate: float, win_loss_ratio: float,
                                    current_price: float, stop_loss_price: float) -> float:
        """
        Calculate position size using Kelly Criterion
        Kelly % = (bp - q) / b
        Where: b = odds (win_loss_ratio), p = win probability, q = loss probability
        """
        if win_rate <= 0 or win_rate >= 1 or win_loss_ratio <= 0:
            return 0

        p = win_rate  # Probability of win
        q = 1 - p     # Probability of loss
        b = win_loss_ratio  # Win/loss ratio

        kelly_percentage = (b * p - q) / b

        # Apply half-Kelly for conservatism
        kelly_percentage *= 0.5

        # Ensure reasonable bounds
        kelly_percentage = max(0, min(kelly_percentage, 0.1))  # Max 10% of capital

        # Calculate dollar amount
        risk_amount = self.initial_capital * kelly_percentage

        # Calculate position size based on stop loss
        risk_per_share = abs(current_price - stop_loss_price)
        if risk_per_share <= 0:
            return 0

        position_size = risk_amount / risk_per_share
        shares = position_size / current_price

        return shares

    def calculate_volatility_adjusted_stop(self, df: pd.DataFrame, current_price: float,
                                         base_stop_pct: float = 0.025) -> float:
        """Calculate stop loss adjusted for volatility"""
        # Calculate recent volatility (20-day)
        returns = df['close'].pct_change().tail(20)
        volatility = returns.std()

        # Adjust stop based on volatility
        # Higher volatility = wider stops
        volatility_multiplier = 1 + (volatility * 2)  # Scale volatility effect
        adjusted_stop_pct = base_stop_pct * volatility_multiplier

        # Ensure reasonable bounds
        adjusted_stop_pct = max(0.015, min(adjusted_stop_pct, 0.08))  # 1.5% to 8%

        stop_price = current_price * (1 - adjusted_stop_pct)
        return stop_price

    def calculate_correlation_matrix(self, symbols: List[str], df_dict: Dict[str, pd.DataFrame],
                                   lookback_days: int = 60) -> pd.DataFrame:
        """Calculate correlation matrix for risk diversification"""
        returns_dict = {}

        for symbol in symbols:
            if symbol in df_dict:
                df = df_dict[symbol]
                if len(df) >= lookback_days:
                    returns = df['close'].pct_change().tail(lookback_days).dropna()
                    returns_dict[symbol] = returns

        if not returns_dict:
            return pd.DataFrame()

        # Create returns DataFrame
        returns_df = pd.DataFrame(returns_dict)

        # Calculate correlation matrix
        correlation_matrix = returns_df.corr()

        return correlation_matrix

    def calculate_portfolio_var(self, positions: Dict[str, Dict], correlation_matrix: pd.DataFrame) -> float:
        """Calculate portfolio Value at Risk using correlation"""
        if not positions or correlation_matrix.empty:
            return 0

        # Extract position weights and volatilities
        weights = []
        volatilities = []

        for symbol, pos in positions.items():
            if symbol in correlation_matrix.columns:
                weight = pos.get('weight', 0)
                volatility = pos.get('volatility', 0.02)  # Default 2% daily vol

                weights.append(weight)
                volatilities.append(volatility)

        if not weights:
            return 0

        weights = np.array(weights)
        volatilities = np.array(volatilities)

        # Extract correlation submatrix for our positions
        symbols = list(positions.keys())
        corr_subset = correlation_matrix.loc[symbols, symbols].values

        # Calculate portfolio variance: w^T * Σ * w
        # Where Σ is the covariance matrix
        cov_matrix = np.outer(volatilities, volatilities) * corr_subset
        portfolio_variance = np.dot(weights.T, np.dot(cov_matrix, weights))

        # Annualize (assuming daily data)
        portfolio_volatility = np.sqrt(portfolio_variance * 252)

        # Calculate VaR (95% confidence, 1-day)
        var_95 = portfolio_volatility * 1.645  # 1.645 is z-score for 95% confidence

        return var_95

    def adjust_position_for_correlation(self, symbol: str, proposed_size: float,
                                      existing_positions: Dict[str, Dict],
                                      correlation_matrix: pd.DataFrame) -> float:
        """Adjust position size based on correlation with existing positions"""
        if not existing_positions or correlation_matrix.empty:
            return proposed_size

        total_correlation_impact = 0

        for existing_symbol, pos in existing_positions.items():
            if existing_symbol in correlation_matrix.columns and symbol in correlation_matrix.columns:
                correlation = correlation_matrix.loc[symbol, existing_symbol]
                existing_weight = pos.get('weight', 0)

                # Reduce position size if highly correlated (>0.7)
                if correlation > 0.7:
                    total_correlation_impact += correlation * existing_weight

        # Reduce position size based on correlation impact
        correlation_adjustment = max(0.5, 1 - total_correlation_impact)

        adjusted_size = proposed_size * correlation_adjustment

        return adjusted_size

    def check_drawdown_limits(self, current_portfolio_value: float) -> bool:
        """Check if portfolio drawdown exceeds limits"""
        if self.initial_capital <= 0:
            return False

        current_drawdown = (self.initial_capital - current_portfolio_value) / self.initial_capital

        if current_drawdown > self.max_drawdown_limit:
            logger.warning(f"Portfolio drawdown {current_drawdown:.2%} exceeds limit {self.max_drawdown_limit:.2%}")
            return False

        return True

    def apply_risk_parity(self, positions: Dict[str, Dict]) -> Dict[str, float]:
        """Apply risk parity to balance risk across positions"""
        if not positions:
            return {}

        # Calculate risk contribution of each position
        risk_contributions = {}
        total_risk = 0

        for symbol, pos in positions.items():
            volatility = pos.get('volatility', 0.02)
            weight = pos.get('weight', 0)

            risk_contribution = volatility * weight
            risk_contributions[symbol] = risk_contribution
            total_risk += risk_contribution

        if total_risk == 0:
            return {symbol: 1/len(positions) for symbol in positions.keys()}

        # Calculate risk parity weights (equal risk contribution)
        target_risk_per_position = total_risk / len(positions)

        risk_parity_weights = {}
        for symbol in positions.keys():
            if risk_contributions[symbol] > 0:
                risk_parity_weights[symbol] = target_risk_per_position / risk_contributions[symbol]
            else:
                risk_parity_weights[symbol] = 1/len(positions)

        # Normalize weights to sum to 1
        total_weight = sum(risk_parity_weights.values())
        if total_weight > 0:
            risk_parity_weights = {k: v/total_weight for k, v in risk_parity_weights.items()}

        return risk_parity_weights

    def get_optimal_position_size(self, symbol: str, analytics: Dict, df: pd.DataFrame,
                                existing_positions: Dict[str, Dict] = None,
                                correlation_matrix: pd.DataFrame = None) -> Dict:
        """Calculate optimal position size with all risk factors considered"""

        current_price = analytics.get('current_price', 0)
        if current_price <= 0:
            return {'shares': 0, 'reason': 'Invalid price'}

        # Get basic parameters
        win_rate = analytics.get('signal_score', 50) / 100  # Convert to decimal
        stop_loss_price = analytics.get('atr14', current_price * 0.025)  # Use ATR or default
        stop_loss_price = current_price - stop_loss_price

        # Calculate win/loss ratio from risk/reward
        rr_ratio = analytics.get('rr3', 2.0)  # Default 2:1
        win_loss_ratio = rr_ratio

        # Calculate Kelly position size
        kelly_shares = self.calculate_kelly_position_size(win_rate, win_loss_ratio,
                                                        current_price, stop_loss_price)

        # Apply volatility adjustment to stop loss
        vol_adjusted_stop = self.calculate_volatility_adjusted_stop(df, current_price)
        risk_per_share = abs(current_price - vol_adjusted_stop)

        # Recalculate position size with volatility-adjusted stop
        if risk_per_share > 0:
            risk_amount = self.initial_capital * self.max_single_position_risk
            adjusted_shares = risk_amount / risk_per_share
            kelly_shares = min(kelly_shares, adjusted_shares)

        # Apply correlation adjustment
        if existing_positions and correlation_matrix is not None:
            kelly_shares = self.adjust_position_for_correlation(symbol, kelly_shares,
                                                              existing_positions, correlation_matrix)

        # Apply portfolio risk limits
        portfolio_var = self.calculate_portfolio_var(existing_positions or {}, correlation_matrix or pd.DataFrame())
        if portfolio_var > self.max_portfolio_risk:
            # Reduce position size to maintain portfolio risk limits
            risk_reduction_factor = self.max_portfolio_risk / portfolio_var
            kelly_shares *= risk_reduction_factor

        # Final bounds checking
        max_shares_by_capital = (self.initial_capital * 0.1) / current_price  # Max 10% of capital
        kelly_shares = min(kelly_shares, max_shares_by_capital)

        # Minimum position size
        min_shares = 10  # At least 10 shares
        kelly_shares = max(kelly_shares, min_shares)

        return {
            'shares': int(kelly_shares),
            'kelly_percentage': (kelly_shares * current_price) / self.initial_capital,
            'risk_per_share': risk_per_share,
            'stop_loss_price': vol_adjusted_stop,
            'volatility_adjusted': True,
            'correlation_adjusted': existing_positions is not None
        }

    def update_portfolio_risk(self, positions: Dict[str, Dict],
                            correlation_matrix: pd.DataFrame) -> Dict:
        """Update portfolio risk metrics"""
        portfolio_var = self.calculate_portfolio_var(positions, correlation_matrix)

        # Calculate diversification ratio (1 / concentration)
        if positions:
            weights = [pos.get('weight', 0) for pos in positions.values()]
            herfindahl_index = sum(w**2 for w in weights)  # Sum of squared weights
            diversification_ratio = 1 / herfindahl_index if herfindahl_index > 0 else 1
        else:
            diversification_ratio = 1

        return {
            'portfolio_var': portfolio_var,
            'diversification_ratio': diversification_ratio,
            'risk_concentration': herfindahl_index,
            'within_limits': portfolio_var <= self.max_portfolio_risk
        }

    def generate_risk_report(self, positions: Dict[str, Dict],
                           correlation_matrix: pd.DataFrame) -> str:
        """Generate comprehensive risk report"""
        risk_metrics = self.update_portfolio_risk(positions, correlation_matrix)

        report = f"""
        === PORTFOLIO RISK REPORT ===
        Portfolio VaR (95%): {risk_metrics['portfolio_var']:.2%}
        Diversification Ratio: {risk_metrics['diversification_ratio']:.2f}
        Risk Concentration: {risk_metrics['risk_concentration']:.3f}
        Within Risk Limits: {'✅' if risk_metrics['within_limits'] else '❌'}

        Position Details:
        """

        for symbol, pos in positions.items():
            weight = pos.get('weight', 0)
            volatility = pos.get('volatility', 0.02)
            contribution = volatility * weight
            report += f"  {symbol}: Weight={weight:.1%}, Risk={contribution:.2%}\n"

        return report