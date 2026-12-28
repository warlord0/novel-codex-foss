FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app

WORKDIR /app

# Upgrade OS packages and create app user in a single layer
RUN apt-get update \
    && apt-get upgrade -y \
    && rm -rf /var/lib/apt/lists/* \
    && useradd -ms /bin/bash webapp

COPY --chown=webapp:webapp requirements.txt requirements-dev.txt ./

# hadolint ignore=DL3013
RUN printf '#!/bin/bash\n\
set -e\n\
alembic upgrade head\n\
exec /usr/local/bin/uvicorn main:app --host 0.0.0.0 --port 8000 --reload' > /start.sh \
    && pip install --no-cache-dir --upgrade pip uv \
    && uv pip install --no-cache --system -r requirements.txt \
    && uv pip install --no-cache --system -r requirements-dev.txt \
    && uv pip install --no-cache --system debugpy watchdog \
    && chmod +x /start.sh

COPY --chown=webapp:webapp . .

USER webapp

EXPOSE 8000
EXPOSE 5678

CMD ["/start.sh"]
