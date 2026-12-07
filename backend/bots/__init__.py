"""Bot package: pluggable signal generators.

Each bot subclasses BaseBot and implements generate_signal(). The bot manager
discovers bots by id and calls the active one on a loop.
"""
from .base import BaseBot, Signal
from .arimasna22 import ArimaSna22Bot
from .cryptolive7ai import CryptoLive7AIBot

ALL_BOTS: list[BaseBot] = [ArimaSna22Bot(), CryptoLive7AIBot()]

BOTS_BY_ID = {b.id: b for b in ALL_BOTS}


def get_bot(bot_id: str) -> BaseBot | None:
    return BOTS_BY_ID.get(bot_id)


def list_bots() -> list[dict]:
    return [
        {
            "id": b.id,
            "name": b.name,
            "description": b.description,
            "symbols": b.symbols,
        }
        for b in ALL_BOTS
    ]