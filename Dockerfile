# Ñawi in one image: the built frontend served by the API.
#
#   docker build -t nawi .
#   docker run -p 8000:8000 -e DATABASE_URL=postgresql://user:pass@host:5432/nawi nawi
#
# With Google Maps (optional, see docs/deployment.md):
#   docker build -t nawi --build-arg VITE_GOOGLE_MAPS_API_KEY=... \
#     --build-arg VITE_GOOGLE_MAPS_MAP_ID=... .
#
# See docs/deployment.md. The data pipeline does not run here: the database is restored
# from a backup (`pg_restore`), so the image only needs the API's own dependencies.

# ── 1. Frontend: static files in /web/dist ──────────────────────────────────────
FROM node:22-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
# Optional Google Maps. Vite bakes these into the bundle at build time, so they must be
# build arguments, not run-time variables. Empty = free OpenFreeMap base map.
ARG VITE_GOOGLE_MAPS_API_KEY=""
ARG VITE_GOOGLE_MAPS_MAP_ID=""
ENV VITE_GOOGLE_MAPS_API_KEY=$VITE_GOOGLE_MAPS_API_KEY \
    VITE_GOOGLE_MAPS_MAP_ID=$VITE_GOOGLE_MAPS_MAP_ID
RUN npm run build

# ── 2. API: Python 3.12 with the project's locked dependencies ──────────────────
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.10.4 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1
WORKDIR /app/backend

# Dependencies first, so code changes reuse this layer. Without the `ml` group: the API
# reads precomputed predictions and does not need scikit-learn, SHAP or MAPIE.
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY backend/ ./
RUN uv sync --frozen --no-dev

COPY --from=web /web/dist /app/frontend/dist
ENV PATH="/app/backend/.venv/bin:$PATH" \
    STATIC_DIR=/app/frontend/dist

# Platforms such as Railway or Render set PORT; locally it is 8000.
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn nawi.api.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
