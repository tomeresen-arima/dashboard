"""
Institutional Order Flow Entry Engine
Real-time WebSocket market data analysis for trade entry confirmation.
"""

import asyncio
import json
import logging
import time
from collections import deque
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

# ============================================================================
# CONFIGURABLE THRESHOLDS
# ============================================================================
ORDERBOOK_RATIO_LONG = 1.8
ORDERBOOK_RATIO_SHORT = 1.8
BUY_SELL_RATIO = 2.0
MIN_VOLUME_MULTIPLIER = 3.0
MAX_SPREAD_PERCENT = 0.5
CVD_LOOKBACK = 60
DEPTH_LEVELS = 20
WS_RECONNECT_DELAY = 5
STALE_DATA_THRESHOLD = 10  # seconds


@dataclass
class OrderFlowState:
    """Real-time order flow state for a symbol."""
    symbol: str
    bids: List[Tuple[float, float]] = field(default_factory=list)
    asks: List[Tuple[float, float]] = field(default_factory=list)
    best_bid: float = 0.0
    best_ask: float = 0.0
    spread: float = 0.0
    spread_pct: float = 0.0
    
    # Trade execution feed
    executed_trades: deque = field(default_factory=lambda: deque(maxlen=1000))
    rolling_buy_volume: float = 0.0
    rolling_sell_volume: float = 0.0
    buy_sell_ratio: float = 1.0
    
    # CVD tracking
    current_cvd: float = 0.0
    cvd_history: deque = field(default_factory=lambda: deque(maxlen=CVD_LOOKBACK))
    cvd_slope: float = 0.0
    
    # Volume metrics
    current_volume: float = 0.0
    volume_history: deque = field(default_factory=lambda: deque(maxlen=60))
    volume_multiplier: float = 1.0
    avg_volume: float = 0.0
    
    # Spread history
    spread_history: deque = field(default_factory=lambda: deque(maxlen=60))
    
    # Liquidity metrics
    liquidity_consumed: float = 0.0
    liquidity_cancelled: float = 0.0
    liquidity_ratio: float = 1.0
    
    # Sweep detection
    sweep_detected: bool = False
    sweep_volume: float = 0.0
    sweep_price: float = 0.0
    
    # Timestamps
    last_update: float = field(default_factory=time.time)
    last_trade_time: float = field(default_factory=time.time)
    
    # Connection state
    ws_connected: bool = False
    data_stale: bool = False


class OrderFlowEngine:
    """
    Institutional Order Flow Entry Engine.
    Uses WebSocket market data to confirm entries with order flow analysis.
    """
    
    def __init__(self, symbols: List[str], exchange_client=None):
        self.symbols = symbols
        self.exchange_client = exchange_client
        self.states: Dict[str, OrderFlowState] = {}
        self.ws_connections: Dict[str, any] = {}
        self.running = False
        self.loop: Optional[asyncio.AbstractEventLoop] = None
        self.ws_task: Optional[asyncio.Task] = None
        self._functional = False
        
        # Initialize states for all symbols
        for symbol in symbols:
            self.states[symbol] = OrderFlowState(symbol=symbol)
        
        logger.info(f"OrderFlowEngine initialized for {len(symbols)} symbols")
    
    async def start(self):
        """Start WebSocket connections and begin processing market data."""
        if self.running:
            return
        
        self.running = True
        self.loop = asyncio.get_event_loop()
        
        # Start WebSocket connections
        for symbol in self.symbols:
            self.ws_task = asyncio.create_task(self._connect_ws(symbol))
        
        # Start stale data checker
        asyncio.create_task(self._stale_data_checker())
        
        logger.info("OrderFlowEngine started")
    
    async def stop(self):
        """Stop all WebSocket connections and processing."""
        self.running = False
        
        # Close all WebSocket connections
        for symbol, ws in self.ws_connections.items():
            if ws:
                await ws.close()
        
        # Cancel WebSocket task
        if self.ws_task:
            self.ws_task.cancel()
        
        logger.info("OrderFlowEngine stopped")
    
    async def _connect_ws(self, symbol: str):
        """Connect to WebSocket streams for a symbol."""
        while self.running:
            try:
                # TODO: Implement actual WebSocket connection to exchange
                # This is a placeholder - actual implementation depends on exchange API
                logger.info(f"Connecting WebSocket for {symbol}")
                
                # Simulate receiving data for now
                await asyncio.sleep(1)
                
            except Exception as e:
                logger.error(f"WebSocket error for {symbol}: {e}")
                await asyncio.sleep(WS_RECONNECT_DELAY)
    
    async def _stale_data_checker(self):
        """Check for stale data and mark symbols as stale if needed."""
        while self.running:
            try:
                current_time = time.time()
                for symbol, state in self.states.items():
                    if current_time - state.last_update > STALE_DATA_THRESHOLD:
                        state.data_stale = True
                        state.ws_connected = False
                        logger.warning(f"[{symbol}] Order flow data is stale")
                    else:
                        state.data_stale = False
                
                await asyncio.sleep(1)
            except Exception as e:
                logger.error(f"Stale data checker error: {e}")
                await asyncio.sleep(1)
    
    def update_orderbook(self, symbol: str, bids: List[Tuple[float, float]], asks: List[Tuple[float, float]]):
        """Update order book state for a symbol."""
        if symbol not in self.states:
            return
        
        state = self.states[symbol]
        state.bids = sorted(bids, key=lambda x: x[0], reverse=True)[:DEPTH_LEVELS]
        state.asks = sorted(asks, key=lambda x: x[0])[:DEPTH_LEVELS]
        
        if state.bids:
            state.best_bid = state.bids[0][0]
        if state.asks:
            state.best_ask = state.asks[0][0]
        
        if state.best_bid > 0 and state.best_ask > 0:
            state.spread = state.best_ask - state.best_bid
            state.spread_pct = (state.spread / state.best_bid) * 100
        
        state.last_update = time.time()
        state.ws_connected = True
    
    def update_trade(self, symbol: str, price: float, quantity: float, side: str, timestamp: float = None):
        """Update trade execution state for a symbol."""
        if symbol not in self.states:
            return
        
        state = self.states[symbol]
        ts = timestamp or time.time()
        
        # Add trade to executed trades
        state.executed_trades.append({
            'price': price,
            'quantity': quantity,
            'side': side,
            'timestamp': ts
        })
        
        # Update rolling volumes
        current_time = time.time()
        rolling_window = 60  # 60 seconds
        
        # Remove trades outside rolling window
        while state.executed_trades and state.executed_trades[0]['timestamp'] < current_time - rolling_window:
            trade = state.executed_trades.popleft()
            if trade['side'] == 'BUY':
                state.rolling_buy_volume -= trade['quantity']
            else:
                state.rolling_sell_volume -= trade['quantity']
        
        # Add new trade volume
        if side == 'BUY':
            state.rolling_buy_volume += quantity
        else:
            state.rolling_sell_volume += quantity
        
        # Update buy/sell ratio
        if state.rolling_sell_volume > 0:
            state.buy_sell_ratio = state.rolling_buy_volume / state.rolling_sell_volume
        elif state.rolling_buy_volume > 0:
            state.buy_sell_ratio = float('inf')
        
        # Update CVD
        if side == 'BUY':
            state.current_cvd += quantity
        else:
            state.current_cvd -= quantity
        
        state.cvd_history.append(state.current_cvd)
        
        # Update CVD slope
        if len(state.cvd_history) >= 2:
            state.cvd_slope = state.cvd_history[-1] - state.cvd_history[-2]
        
        # Update volume metrics
        state.current_volume += quantity
        state.volume_history.append(state.current_volume)
        
        if len(state.volume_history) > 1:
            state.avg_volume = sum(state.volume_history) / len(state.volume_history)
            if state.avg_volume > 0:
                state.volume_multiplier = state.current_volume / state.avg_volume
        
        # Update spread history
        state.spread_history.append(state.spread_pct)
        
        state.last_trade_time = ts
        state.last_update = time.time()
        state.ws_connected = True
    
    def check_orderbook_imbalance(self, symbol: str, side: str) -> Tuple[bool, Dict]:
        """
        Check order book imbalance for entry confirmation.
        Returns (passed, metrics)
        """
        if symbol not in self.states:
            return False, {}
        
        state = self.states[symbol]
        
        if not state.bids or not state.asks:
            return False, {"reason": "empty_orderbook"}
        
        if state.data_stale:
            return False, {"reason": "stale_data"}
        
        # Calculate depth ratio
        bid_depth = sum(qty for _, qty in state.bids)
        ask_depth = sum(qty for _, qty in state.asks)
        
        if ask_depth == 0:
            return False, {"reason": "zero_ask_depth"}
        
        depth_ratio = bid_depth / ask_depth
        
        # Check against thresholds
        if side == "BUY":
            passed = depth_ratio >= ORDERBOOK_RATIO_LONG
        else:
            passed = depth_ratio <= (1.0 / ORDERBOOK_RATIO_SHORT)
        
        metrics = {
            "depth_ratio": depth_ratio,
            "bid_depth": bid_depth,
            "ask_depth": ask_depth,
            "passed": passed
        }
        
        return passed, metrics
    
    def check_aggressive_order_flow(self, symbol: str, side: str) -> Tuple[bool, Dict]:
        """
        Check aggressive buy/sell ratio for entry confirmation.
        Returns (passed, metrics)
        """
        if symbol not in self.states:
            return False, {}
        
        state = self.states[symbol]
        
        if state.data_stale:
            return False, {"reason": "stale_data"}
        
        # Check buy/sell ratio
        if side == "BUY":
            passed = state.buy_sell_ratio >= BUY_SELL_RATIO
        else:
            passed = state.buy_sell_ratio <= (1.0 / BUY_SELL_RATIO)
        
        metrics = {
            "buy_sell_ratio": state.buy_sell_ratio,
            "rolling_buy_volume": state.rolling_buy_volume,
            "rolling_sell_volume": state.rolling_sell_volume,
            "passed": passed
        }
        
        return passed, metrics
    
    def check_cvd_trend(self, symbol: str, side: str) -> Tuple[bool, Dict]:
        """
        Check CVD trend for entry confirmation.
        Returns (passed, metrics)
        """
        if symbol not in self.states:
            return False, {}
        
        state = self.states[symbol]
        
        if len(state.cvd_history) < 2:
            return False, {"reason": "insufficient_cvd_data"}
        
        if state.data_stale:
            return False, {"reason": "stale_data"}
        
        # Check CVD slope aligns with trade direction
        if side == "BUY":
            passed = state.cvd_slope > 0
        else:
            passed = state.cvd_slope < 0
        
        metrics = {
            "cvd": state.current_cvd,
            "cvd_slope": state.cvd_slope,
            "cvd_history_length": len(state.cvd_history),
            "passed": passed
        }
        
        return passed, metrics
    
    def check_volume_spike(self, symbol: str) -> Tuple[bool, Dict]:
        """
        Check for volume spike above minimum threshold.
        Returns (passed, metrics)
        """
        if symbol not in self.states:
            return False, {}
        
        state = self.states[symbol]
        
        if state.data_stale:
            return False, {"reason": "stale_data"}
        
        passed = state.volume_multiplier >= MIN_VOLUME_MULTIPLIER
        
        metrics = {
            "volume_multiplier": state.volume_multiplier,
            "current_volume": state.current_volume,
            "avg_volume": state.avg_volume,
            "passed": passed
        }
        
        return passed, metrics
    
    def check_spread_quality(self, symbol: str) -> Tuple[bool, Dict]:
        """
        Check if spread is within acceptable threshold.
        Returns (passed, metrics)
        """
        if symbol not in self.states:
            return False, {}
        
        state = self.states[symbol]
        
        if state.data_stale:
            return False, {"reason": "stale_data"}
        
        passed = state.spread_pct <= MAX_SPREAD_PERCENT
        
        metrics = {
            "spread": state.spread,
            "spread_pct": state.spread_pct,
            "passed": passed
        }
        
        return passed, metrics
    
    def detect_orderbook_sweep(self, symbol: str) -> Tuple[bool, Dict]:
        """
        Detect order book sweep events (large market orders eating through liquidity).
        Returns (detected, metrics)
        """
        if symbol not in self.states:
            return False, {}
        
        state = self.states[symbol]
        
        # Simple sweep detection: large volume in last trade
        if state.executed_trades:
            last_trade = state.executed_trades[-1]
            # Sweep if single trade volume > 5x average trade size
            # This is a simplified detection - can be enhanced
            sweep_threshold = state.avg_volume * 5 if state.avg_volume > 0 else 1000
            state.sweep_detected = last_trade['quantity'] >= sweep_threshold
            state.sweep_volume = last_trade['quantity']
            state.sweep_price = last_trade['price']
        
        metrics = {
            "sweep_detected": state.sweep_detected,
            "sweep_volume": state.sweep_volume,
            "sweep_price": state.sweep_price
        }
        
        return state.sweep_detected, metrics
    
    def check_liquidity_consumption(self, symbol: str) -> Tuple[bool, Dict]:
        """
        Check liquidity consumption vs cancellation ratio.
        Returns (passed, metrics)
        """
        if symbol not in self.states:
            return False, {}
        
        state = self.states[symbol]
        
        if state.data_stale:
            return False, {"reason": "stale_data"}
        
        # Liquidity consumed should be higher than cancelled for healthy market
        passed = state.liquidity_ratio >= 1.0
        
        metrics = {
            "liquidity_consumed": state.liquidity_consumed,
            "liquidity_cancelled": state.liquidity_cancelled,
            "liquidity_ratio": state.liquidity_ratio,
            "passed": passed
        }
        
        return passed, metrics
    
    def confirm_entry(self, symbol: str, side: str) -> Tuple[bool, Dict]:
        """
        Run all confirmation checks for entry.
        Returns (confirmed, results)
        """
        if symbol not in self.states:
            return False, {"error": "symbol_not_found"}
        
        state = self.states[symbol]
        results = {
            "symbol": symbol,
            "side": side,
            "timestamp": time.time(),
            "checks": {}
        }
        
        # Check if WebSocket is connected and data is fresh
        if not state.ws_connected or state.data_stale:
            return False, {"error": "ws_disconnected_or_stale"}
        
        # Run all confirmation checks
        checks = [
            ("orderbook_imbalance", self.check_orderbook_imbalance(symbol, side)),
            ("aggressive_order_flow", self.check_aggressive_order_flow(symbol, side)),
            ("cvd_trend", self.check_cvd_trend(symbol, side)),
            ("volume_spike", self.check_volume_spike(symbol)),
            ("spread_quality", self.check_spread_quality(symbol)),
            ("liquidity_consumption", self.check_liquidity_consumption(symbol)),
        ]
        
        all_passed = True
        for check_name, (passed, metrics) in checks:
            results["checks"][check_name] = {
                "passed": passed,
                "metrics": metrics
            }
            if not passed:
                all_passed = False
        
        # Sweep detection is optional (nice to have, not required)
        sweep_detected, sweep_metrics = self.detect_orderbook_sweep(symbol)
        results["checks"]["sweep_detection"] = {
            "passed": sweep_detected,
            "metrics": sweep_metrics
        }
        
        results["confirmed"] = all_passed
        return all_passed, results
    
    def get_state(self, symbol: str) -> Optional[OrderFlowState]:
        """Get current state for a symbol."""
        return self.states.get(symbol)
    
    def is_healthy(self, symbol: str) -> bool:
        """Check if order flow data is healthy for a symbol."""
        if not self._functional:
            return False
        
        if symbol not in self.states:
            return False
        
        state = self.states[symbol]
        return state.ws_connected and not state.data_stale
    
    def get_entry_log_data(self, symbol: str) -> Dict:
        """Get data for entry logging."""
        if symbol not in self.states:
            return {}
        
        state = self.states[symbol]
        return {
            "bid_ask_ratio": state.best_bid / state.best_ask if state.best_ask > 0 else 0,
            "buy_volume": state.rolling_buy_volume,
            "sell_volume": state.rolling_sell_volume,
            "cvd": state.current_cvd,
            "cvd_slope": state.cvd_slope,
            "volume_multiplier": state.volume_multiplier,
            "spread": state.spread,
            "spread_pct": state.spread_pct,
            "sweep_detected": state.sweep_detected,
            "liquidity_consumed": state.liquidity_consumed,
            "highest_price": state.best_bid,
            "max_unrealized_profit_pct": 0.0,
            "trailing_stop_price": None,
        }


# Global instance
_order_flow_engine: Optional[OrderFlowEngine] = None


def get_order_flow_engine() -> Optional[OrderFlowEngine]:
    """Get global OrderFlowEngine instance."""
    return _order_flow_engine


def init_order_flow_engine(symbols: List[str], exchange_client=None) -> OrderFlowEngine:
    """Initialize and return OrderFlowEngine instance."""
    global _order_flow_engine
    _order_flow_engine = OrderFlowEngine(symbols, exchange_client)
    return _order_flow_engine
