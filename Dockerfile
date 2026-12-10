# syntax=docker/dockerfile:1

# ---- Frontend build -------------------------------------------------------------
FROM node:22-alpine AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
# The npm cache mount survives rebuilds (even --no-cache), so a flaky network only hurts once.
RUN --mount=type=cache,target=/root/.npm \
    npm config set fetch-retries 5 && npm config set fetch-retry-maxtimeout 120000 && \
    (npm ci --no-audit --no-fund --prefer-offline || (sleep 5 && npm ci --no-audit --no-fund --prefer-offline))
COPY frontend/ ./
RUN npm run build

# ---- Runtime ---------------------------------------------------------------------
FROM python:3.13-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    JENGA_DATA_DIR=/data \
    JENGA_STATIC_DIR=/app/static

WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --retries 5 --timeout 60 -r requirements.txt

COPY backend/ ./
COPY --from=frontend /build/dist /app/static
COPY docker/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh && useradd --system --uid 1000 --home /app jenga

EXPOSE 8080
VOLUME ["/data"]
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8080/api/health', timeout=4).status == 200 else 1)"

ENTRYPOINT ["/entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080", "--proxy-headers", "--forwarded-allow-ips", "*"]
