# One image for both processes. Not yet built or run: no Docker on the development machine.
FROM node:26-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY backend/ ./
RUN pip install --no-cache-dir ".[gcp]" && useradd --system --uid 10001 app
COPY --from=web /web/dist ./web
ENV RELIEFOPS_STATIC_DIR=/app/web PYTHONUNBUFFERED=1
USER app
# Worker: override the command with `python -m app.worker`.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080} --no-access-log"]
