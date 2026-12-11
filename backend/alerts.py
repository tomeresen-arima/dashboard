"""Price alert system."""
from __future__ import annotations

import asyncio
import json
import os
from datetime import datetime, timezone

ALERTS_FILE = os.path.join(os.path.dirname(__file__), "alerts.json")


class AlertManager:
    """Manages price alerts."""

    def __init__(self):
        self.alerts: list[dict] = []
        self._load()

    def _load(self):
        if os.path.exists(ALERTS_FILE):
            try:
                with open(ALERTS_FILE) as f:
                    self.alerts = json.load(f)
            except Exception:
                self.alerts = []

    def _save(self):
        with open(ALERTS_FILE + ".tmp", "w") as f:
            json.dump(self.alerts, f, indent=2)
        os.replace(ALERTS_FILE + ".tmp", ALERTS_FILE)

    def create_alert(
        self,
        user_id: int,
        symbol: str,
        condition: str,  # "above", "below", "crosses_up", "crosses_down"
        target_price: float,
        note: str = "",
    ) -> dict:
        """Create a price alert."""
        alert = {
            "id": len(self.alerts) + 1,
            "user_id": user_id,
            "symbol": symbol,
            "condition": condition,
            "target_price": target_price,
            "note": note,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "triggered": False,
            "triggered_at": None,
        }
        self.alerts.append(alert)
        self._save()
        return alert

    def delete_alert(self, alert_id: int, user_id: int) -> bool:
        """Delete an alert."""
        original_len = len(self.alerts)
        self.alerts = [
            a for a in self.alerts
            if not (a["id"] == alert_id and a["user_id"] == user_id)
        ]
        if len(self.alerts) < original_len:
            self._save()
            return True
        return False

    def get_user_alerts(self, user_id: int) -> list[dict]:
        """Get all alerts for a user."""
        return [a for a in self.alerts if a["user_id"] == user_id]

    def check_alerts(self, prices: dict[str, float]) -> list[dict]:
        """Check alerts against current prices. Returns triggered alerts."""
        triggered = []
        now = datetime.now(timezone.utc).isoformat()

        for alert in self.alerts:
            if alert["triggered"]:
                continue

            sym = alert["symbol"]
            if sym not in prices:
                continue

            current = prices[sym]
            target = alert["target_price"]
            condition = alert["condition"]

            hit = False
            if condition == "above" and current >= target:
                hit = True
            elif condition == "below" and current <= target:
                hit = True
            elif condition == "crosses_up" and current >= target:
                hit = True
            elif condition == "crosses_down" and current <= target:
                hit = True

            if hit:
                alert["triggered"] = True
                alert["triggered_at"] = now
                triggered.append(alert)

        if triggered:
            self._save()

        return triggered


# Global instance
alert_manager = AlertManager()