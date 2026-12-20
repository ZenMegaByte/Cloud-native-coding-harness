FROM node:24-slim AS web
WORKDIR /web
COPY apps/frontend/package*.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY apps/frontend/ ./
RUN npm run build

FROM ghcr.io/astral-sh/uv:0.13.15 AS uv
FROM python:3.12-slim-trixie
COPY --from=uv /uv /usr/local/bin/
WORKDIR /app
COPY packages/python/telemetry packages/python/telemetry
COPY services/orchestrator services/orchestrator
COPY apps/api apps/api
RUN uv sync --project apps/api --locked --no-dev --no-editable --no-cache
COPY database/migrations database/migrations
COPY alembic.ini .
COPY --from=web /web/dist /app/web
ENV PATH=/app/apps/api/.venv/bin:$PATH PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 10001:10001
CMD ["uvicorn","prprdk_api.main:app","--host","0.0.0.0","--port","8000"]
