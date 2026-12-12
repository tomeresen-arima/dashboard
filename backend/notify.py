"""Optional Telegram alerts. Failures never affect trading."""
from __future__ import annotations

import httpx

import security


async def telegram(st, text: str) -> bool:
    token = security.decrypt(st.telegram_token_enc)
    if not token or not st.telegram_chat_id:
        return False
    try:
        async with httpx.AsyncClient(timeout=6) as client:
            r = await client.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json={"chat_id": st.telegram_chat_id, "text": text},
            )
        return r.status_code == 200
    except Exception:
        return False  # never log the URL: it contains the token
