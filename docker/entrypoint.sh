#!/bin/sh
# Bring the schema up to date before serving, so an upgraded image never runs
# against an old database.
set -e
mkdir -p /data/uploads
cd /app
alembic upgrade head
exec uvicorn main:app --host 0.0.0.0 --port 8000
