# All-in-one image: builds the React frontend, then serves it from FastAPI.
# Use this if you prefer a SINGLE Render service (no Vercel).
# On Render: New -> Web Service -> Docker (uses this Dockerfile).
# On Fly.io: fly launch / fly deploy (uses fly.toml)

# ---- Stage 1: build the React frontend ----
FROM node:20-slim AS frontend
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm install --silent
COPY frontend/ ./
RUN npm run build

# ---- Stage 2: Python backend that serves the built frontend ----
FROM python:3.12-slim
WORKDIR /app

# Install system deps for ccxt (minimal)
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc g++ \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir --no-compile -r backend/requirements.txt

COPY backend/ ./backend/
COPY --from=frontend /app/frontend/dist ./frontend/dist

# Persist SQLite here (attach a disk at /app/data for real data).
ENV DATABASE_URL=sqlite+aiosqlite:////app/data/app.db
ENV PORT=8080
# Memory optimizations for small machines (512MB)
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONHASHSEED=random
EXPOSE 8080

WORKDIR /app/backend
# Use single worker to save memory (was 422MB VM, OOM on 256MB machines)
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT} --workers 1 --limit-max-requests 1000"]
