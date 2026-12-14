# Arima Crypto Trading

> **v2:** rule-based strategies with stops, risk limits, backtester, Telegram alerts. See
> `BACKTEST_RESULTS.md` for honest results (no proven profit). Live trading is spot-only and
> off unless `LIVE_TRADING_ENABLED=true`. Run tests: `cd backend && pytest`.

A full-stack crypto trading dashboard that loads signals from two bots
(`arimasna22.py` and `cryptolive7ai.py`), shows live prices / sentiment / news,
and can place real trades on exchanges via API keys (ccxt). Includes user login
and a **€1 / year Pro** subscription — as cheap as a coffee.

> ⚠️ **Risk warning.** Live trading places real orders with real money. Start
> with `testnet` enabled and small amounts. Nothing here is financial advice.

## Features

- **Two pluggable bots** (`backend/bots/`):
  - `arimasna22.py` — momentum + sentiment confluence.
  - `cryptolive7ai.py` — strong-trend follow with sentiment confirmation.
  - Add more by subclassing `BaseBot` and registering in `bots/__init__.py`.
- **Live signals** streamed to the dashboard (polling the backend).
- **Live price feed** (ccxt public tickers) and **sentiment** (momentum +
  Fear & Greed index), plus **news headlines** (CryptoCompare).
- **Trading** on Binance/Coinbase/Kraken/Bybit/OKX via ccxt, with:
  - per-user **leverage** and **max open positions**,
  - **paper** (simulated) or **live** mode,
  - manual orders and bot auto-trading.
- **Encrypted API credentials** at rest (Fernet, AES + HMAC); secrets are
  decrypted only in memory at call time and never returned to the browser.
- **Auth + Pro subscription** (€1/year) with a mock checkout you can swap for
  Stripe.
- **Profitability preview** per bot (trades, win rate, PnL).

## Layout

```
backend/            FastAPI app
  main.py           app + lifespan (init DB, start bot loop, serve frontend)
  config.py         settings / secrets
  database.py       SQLAlchemy models (User, UserSettings, Trade)
  security.py       Fernet encryption for API secrets
  auth.py           JWT + password hashing
  feeds.py          prices / sentiment / news
  exchange.py       ccxt execution (live + paper), leverage & limits
  bot_manager.py    background loop: refresh -> signal -> auto-trade
  subscriptions.py  Pro state (€1/year)
  bots/             arimasna22.py, cryptolive7ai.py, base.py
  routers/          auth, settings, bots, trades, market, subscription
frontend/           React + Vite
  src/pages/        Login, Dashboard, Bots, Trades, Settings, Subscription
```

## Run

### 1. Backend (API on :8000)

```bash
./run_backend.sh
```

This creates a venv at `~/.arima-venv` (override with `ARIMA_VENV=`), installs
requirements, and runs uvicorn with reload. The database is created at
`backend/../data/app.db`.

### 2. Frontend (dev on :5173, proxies /api to :8000)

```bash
./run_frontend.sh
```

### 3. Production (single origin)

```bash
./build_frontend.sh   # builds frontend/dist
./run_backend.sh      # serves the built SPA at http://localhost:8000
```

## Deployment (GitHub → Vercel + Render)

Push the repo to GitHub, then:

### Option A — Vercel (frontend) + Render (backend) — recommended

1. **Backend on Render**
   - Render → *New → Blueprint* → select the repo (reads `render.yaml`).
   - Set `CORS_ORIGINS` to your Vercel URL (e.g. `https://arima.vercel.app`).
   - `APP_SECRET_KEY` and `ENCRYPTION_KEY` are auto-generated.
   - Persistent disk keeps SQLite at `/var/data/app.db` (paid plan; remove the
     `disk:` block in `render.yaml` to run on the free plan — data then resets).
2. **Frontend on Vercel**
   - Vercel → *Add New → Project* → import the repo.
   - Set **Root Directory** to `frontend` (Project Settings → General) — the
     config lives in `frontend/vercel.json`; with any other root directory the
     build fails with `cd: frontend: No such file or directory`.
   - Edit `frontend/vercel.json` → `rewrites[0].destination` to your real Render backend
     URL (`https://<name>.onrender.com`).
   - The `/api/*` rewrite proxies to the backend, so the httpOnly auth cookie
     stays same-origin and works.

### Option B — single Render service (Docker, no Vercel)

- Render → *New → Web Service* → choose **Docker** (uses `Dockerfile`).
- The image builds the frontend and serves it from FastAPI on `$PORT`.
- Attach a disk at `/app/data` and set `DATABASE_URL` accordingly for real data.

### Environment variables (set in the host's dashboard)

| Var | Purpose |
|-----|---------|
| `APP_SECRET_KEY` | JWT signing secret (**required**; must be non-default in production) |
| `ENCRYPTION_KEY` | dedicated Fernet key for exchange credentials (**required when `COOKIE_SECURE=true`**) |
| `DATABASE_URL` | SQLite path (point at a persistent disk) |
| `CORS_ORIGINS` | allowed frontend origin(s) |
| `COOKIE_SECURE` | `true` behind HTTPS |
| `LIVE_TRADING_ENABLED` | master switch for real orders |
| `STRIPE_SECRET_KEY` / `STRIPE_WEBHOOK_SECRET` | real €1/yr payments |

> The backend must run on a host with a **persistent filesystem** (Render disk,
> Docker volume) for SQLite. Serverless-only hosts (e.g. Vercel Python
> functions) are not suitable because of the background bot loop + SQLite.

## Configuration

Copy `.env.example` to `backend/.env` (or export env vars):

- `APP_SECRET_KEY` — **set this** to a long random value in production.
- `ENCRYPTION_KEY` — dedicated Fernet key for exchange credentials. Required in production
  (`COOKIE_SECURE=true`); locally it falls back to a key derived from `APP_SECRET_KEY`.
  Keys saved under the derived key still decrypt after you set one (re-encrypted on next save).
- `CORS_ORIGINS` — allowed frontend origins.

Generate secrets:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

## API

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/api/auth/register` | create account |
| POST | `/api/auth/login` | get JWT |
| GET  | `/api/auth/me` | current user + subscription |
| GET/PUT | `/api/settings` | exchange creds, leverage, bot, live/auto |
| GET  | `/api/bots` | list bots |
| GET  | `/api/bots/signals` | global live signals |
| GET  | `/api/bots/my-signals` | your signals |
| GET  | `/api/bots/profitability` | per-bot PnL preview |
| GET/POST | `/api/trades` | list / place (paper or live) |
| POST | `/api/trades/{id}/close` | close a trade |
| GET  | `/api/market/prices\|sentiment\|news` | live feeds |
| GET/POST | `/api/subscription` `/subscribe` | Pro status / activate |

Interactive docs: `http://localhost:8000/docs`.

## Notes / production hardening

- Replace the mock subscription with Stripe Checkout + a verified webhook that
  calls `subscriptions.activate_pro`.
- Use a real `APP_SECRET_KEY` and a dedicated `ENCRYPTION_KEY` (enforced when `COOKIE_SECURE=true`).
- Exchange keys: trade permission only, never withdrawal; changing keys or enabling live
  trading requires step-up confirmation (2FA code if enabled, else your password). Use
  Settings → Test connection after saving; if your exchange requires an IP allowlist,
  allow the server's egress IP (note: Fly/Render egress IPs rotate unless a dedicated IP is attached).
- Put the app behind HTTPS and a production ASGI server; set `CORS_ORIGINS`.
- The sentiment feed is a transparent heuristic (momentum + Fear & Greed), not
  a trained model — swap `feeds._sentiment_from_change` for a real model.
- Rate/position limits are enforced in `exchange.execute_trade`.