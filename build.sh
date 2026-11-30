#!/usr/bin/env bash
# Build da API no Render.
# Start command sugerido: gunicorn setup.wsgi:application --bind 0.0.0.0:$PORT
set -o errexit

echo "Installing uv..."
pip install uv

echo "Installing dependencies..."
uv sync --frozen --no-default-groups --no-install-project

echo "Running migrations..."
uv run --no-sync python manage.py migrate --noinput

echo "Collecting static files..."
uv run --no-sync python manage.py collectstatic --noinput

echo "Build process completed successfully!"
