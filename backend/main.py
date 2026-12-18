from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

import bot_manager
import feeds
import ws_manager
from config import BASE_DIR, settings
from database import init_db
from routers import admin, auth, bots, legacy, market, settings as settings_router, subscription, trades, stocks, screeners


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    bot_manager.start()
    ws_manager.manager.start()
    try:
        yield
    finally:
        bot_manager.stop()
        ws_manager.manager.stop()


app = FastAPI(title=settings.app_name, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(settings_router.router)
app.include_router(bots.router)
app.include_router(trades.router)
app.include_router(market.router)
app.include_router(subscription.router)
app.include_router(stocks.router)
app.include_router(screeners.router)
app.include_router(legacy.router)
app.include_router(admin.router)


@app.get("/api/health")
async def health():
    return {"status": "ok", "app": settings.app_name}


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket endpoint for real-time market data streaming."""
    await ws_manager.manager.connect(websocket)
    try:
        # Send initial data
        snap = await feeds.get_market_snapshot()
        await websocket.send_json({
            "type": "connected",
            "data": {
                "prices": {s: p.get("price", 0) for s, p in snap.get("prices", {}).items()},
                "symbols": list(snap.get("prices", {}).keys()),
            },
        })
        while True:
            # Keep connection alive, wait for client messages
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.manager.disconnect(websocket)


# ---- Serve built React frontend (if present) ----
FRONTEND_DIST = BASE_DIR / "frontend" / "dist"
if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{full_path:path}")
    async def spa(full_path: str):
        # Never fall through to the SPA for unknown API routes.
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        # Resolve safely to prevent path traversal outside the dist dir.
        candidate = (FRONTEND_DIST / full_path).resolve()
        dist_root = FRONTEND_DIST.resolve()
        if dist_root in candidate.parents and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(FRONTEND_DIST / "index.html")