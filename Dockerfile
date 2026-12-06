# All-in-one image: builds the React frontend, then serves it from FastAPI.
# Use this if you prefer a SINGLE Render service (no Vercel).
# On Render: New -> Web Service -> Docker (uses this Dockerfile).

# ---- Stage 1: build the React frontend ----
FROM node:20-slim AS frontend
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm install
COPY frontend/ ./
RUN npm run build

# ---- Stage 2: Python backend that serves the built frontend ----
FROM python:3.12-slim
WORKDIR /app

COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY backend/ ./backend/
COPY --from=frontend /app/frontend/dist ./frontend/dist

# Persist SQLite here (attach a Render disk at /app/data for real data).
ENV DATABASE_URL=sqlite+aiosqlite:////app/data/app.db
ENV PORT=8000
EXPOSE 8000

WORKDIR /app/backend
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT}"]