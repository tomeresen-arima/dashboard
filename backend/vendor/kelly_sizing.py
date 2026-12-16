def calculate_kelly_position_size(win_rate, avg_win, avg_loss, capital, max_risk=0.02):
    """
    Kelly Criterion: f* = (bp - q) / b
    where b = avg_win/avg_loss, p = win_rate, q = loss_rate
    """
    if avg_loss == 0: return capital * 0.01  # Avoid division by zero
    
    b = avg_win / avg_loss  # Win/loss ratio
    p = win_rate  # Probability of win
    q = 1 - p  # Probability of loss
    
    kelly_fraction = (b * p - q) / b
    # Apply fractional Kelly (more conservative) and risk limits
    kelly_fraction = max(0, min(kelly_fraction * 0.5, max_risk))
    
    return capital * kelly_fraction