#!/usr/bin/env bash
set -euo pipefail

echo "Building React frontend..."
cd frontend
npm ci
# Same origin as Django on Render — API calls use relative /api/... paths
export VITE_API_BASE_URL=""
npm run build
cd ..

echo "Installing Python dependencies..."
cd backend
pip install -r requirements.txt

echo "Collecting static files..."
python manage.py collectstatic --noinput
cd ..

echo "Build complete."
