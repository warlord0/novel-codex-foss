# Production image: the API plus the built frontend, served from one port.
# Development uses api/Dockerfile and frontend/Dockerfile via compose.dev.yml.

FROM --platform=$BUILDPLATFORM node:20-alpine AS frontend
WORKDIR /app
RUN apk upgrade --no-cache
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ .
RUN npm run build

FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    ENVIRONMENT=production \
    DATABASE_URL=sqlite:////data/novel_codex.db
WORKDIR /app

RUN apt-get update \
    && apt-get upgrade -y \
    && rm -rf /var/lib/apt/lists/* \
    && useradd -ms /bin/bash webapp \
    && mkdir /data \
    && chown webapp:webapp /data

COPY api/requirements.txt ./
# hadolint ignore=DL3013
RUN pip install --no-cache-dir uv \
    && uv pip install --no-cache --system -r requirements.txt

COPY --chown=webapp:webapp api/ .
COPY --from=frontend --chown=webapp:webapp /app/dist ./static
# Cover images are saved to uploads/ relative to the app; keep them in the data volume.
RUN rm -rf uploads && ln -s /data/uploads uploads
COPY docker/entrypoint.sh /entrypoint.sh

# hadolint ignore=DL3066
USER webapp
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/v1/auth/status')"]
CMD ["/entrypoint.sh"]
