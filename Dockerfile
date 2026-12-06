# syntax=docker/dockerfile:1
# ---------------------------------------------------------------------------
# Stage 1 - build the React/Vite client
# ---------------------------------------------------------------------------
FROM node:26-alpine AS build
RUN apk upgrade --no-cache
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY index.html vite.config.js tailwind.config.js postcss.config.js ./
COPY src ./src
RUN npm run build

# ---------------------------------------------------------------------------
# Stage 2 - FastAPI runtime serving the API and the built client on $PORT
# ---------------------------------------------------------------------------
FROM python:3-alpine
# The date keys the build cache so this layer installs today's OS fixes; AppJet keeps it current on deploy.
RUN echo "os-refresh 2026-12-06" && apk upgrade --no-cache
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir --upgrade pip && pip install --no-cache-dir -r requirements.txt
COPY . .
COPY --from=build /app/dist ./dist
ENV PORT=8001 \
    PYTHONUNBUFFERED=1 \
    HOME=/app \
    STATIC_DIR=/app/dist \
    DATABASE_PATH=/app/documind.db \
    UPLOAD_DIR=/app/storage/uploads \
    BACKUP_DIR=/app/backups \
    SAMPLE_DIR=/app/samples
RUN mkdir -p /app/storage/uploads /app/backups /app/samples /app/__pycache__ \
    && chown -R 10001:10001 /app
USER 10001:10001
EXPOSE 8001
# seed_demo.py is idempotent: it creates the demo accounts and sample PDFs only
# when they are missing, so the container is demo-ready on first boot.
CMD ["sh", "-c", "python seed_demo.py && python -m uvicorn main:app --host 0.0.0.0 --port ${PORT:-8001}"]
