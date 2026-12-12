"""WebSocket manager for real-time streaming."""
from __future__ import annotations

import asyncio
import json
from typing import Set

from fastapi import WebSocket, WebSocketDisconnect

import feeds
import bot_manager


class WSManager:
    """Manages WebSocket connections and broadcasting."""

    def __init__(self):
        self.active_connections: Set[WebSocket] = set()
        self._broadcast_task: asyncio.Task | None = None
        self._running = False

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.add(websocket)

    def disconnect(self, websocket: WebSocket):
        self.active_connections.discard(websocket)

    async def broadcast(self, message: dict):
        """Broadcast a message to all connected clients."""
        text = json.dumps(message)
        for connection in list(self.active_connections):
            try:
                await connection.send_text(text)
            except Exception:
                self.disconnect(connection)

    async def _loop(self):
        """Background loop that pushes market data to clients."""
        self._running = True
        last_prices = {}
        last_signals_count = 0

        while self._running:
            try:
                # Get current market data
                snap = await feeds.get_market_snapshot()
                current_prices = {}
                for sym, p in snap.get("prices", {}).items():
                    current_prices[sym] = p.get("price", 0)

                # Only broadcast if prices changed
                if current_prices != last_prices:
                    await self.broadcast({
                        "type": "prices",
                        "data": current_prices,
                    })
                    last_prices = current_prices

                # Check for new signals
                signals = bot_manager.get_global_signals(10)
                if len(signals) > last_signals_count:
                    await self.broadcast({
                        "type": "signals",
                        "data": signals,
                    })
                    last_signals_count = len(signals)

            except Exception:
                pass

            await asyncio.sleep(2)

    def start(self):
        if self._broadcast_task is None or self._broadcast_task.done():
            self._broadcast_task = asyncio.create_task(self._loop())

    def stop(self):
        self._running = False
        if self._broadcast_task:
            self._broadcast_task.cancel()


# Global manager instance
manager = WSManager()