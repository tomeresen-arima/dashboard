"""Bot registry. The two original ids are kept so saved settings still work."""
from .base import SYMBOLS, BaseBot, Signal

ALL_BOTS = [
    BaseBot("arimasna22", "ArimaSNA22 · Dip Buyer", "dip",
            "Daily candles. Buys a short sharp dip while price is above its 50-day "
            "average. Exits when price recovers above its 10-day average, at a wide "
            "stop, or after 30 days."),
    BaseBot("cryptolive7ai", "CryptoLive7AI · Trend Target", "steady",
            "Daily candles. Buys strength above the 50-day average, takes profit at "
            "3x daily range, stop at 5x, exits after 24 days."),
    BaseBot("swing4h", "Swing 4H (experimental)", "active",
            "4-hour candles, more trades. Lost money slightly on 2025-2026 test "
            "data: paper trade only."),
]
BOTS_BY_ID = {b.id: b for b in ALL_BOTS}


def get_bot(bot_id: str) -> BaseBot | None:
    return BOTS_BY_ID.get(bot_id)


def list_bots() -> list[dict]:
    return [{"id": b.id, "name": b.name, "description": b.description,
             "symbols": b.symbols, "preset": b.preset, "timeframe": b.timeframe,
             "params": b.params.to_dict()} for b in ALL_BOTS]
