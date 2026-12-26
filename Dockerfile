# Multi-stage build: Node 20 (Vite SPA) -> Python 3.11-slim (FastAPI runtime)

# Stage 1: Build React + Vite Companion UI
FROM node:20-alpine AS frontend-builder
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: Python FastAPI Runtime
FROM python:3.11-slim AS runtime
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SQLITE_PATH=/data/broker.db

RUN mkdir -p /data
COPY backend/pyproject.toml ./
COPY backend/src ./src
RUN pip install --no-cache-dir .
COPY chapters ./chapters
COPY --from=frontend-builder /app/frontend/dist ./static

EXPOSE 8000
# Keep single worker while SessionRegistry, UIHub, and token rate limiter are in-memory.
# Override FORWARDED_ALLOW_IPS in production to trust your reverse proxy IP.
ENV FORWARDED_ALLOW_IPS=127.0.0.1
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--ws-ping-interval", "20", "--ws-ping-timeout", "20"]
