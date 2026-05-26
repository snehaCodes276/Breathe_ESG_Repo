# Breathe ESG Prototype (Django REST + React)

This is a 4-day style prototype for ingesting emissions-relevant data from:
1. SAP fuel/procurement exports (flat CSV)
2. Utility electricity exports (portal CSV)
3. Corporate travel exports (Concur-like CSV)

Then normalizing it into an analyst review queue with parse failures, suspicion flags, and an audit-locking approval workflow.

## Demo credentials (seeded by `seed_demo`)

- `analyst@demo.co` / `Breathe123!`
- `auditor@demo.co` / `Breathe123!`
- `admin@demo.co` / `Breathe123!`

Tenant: `Breathe DemoCo`

## Backend (Django)

From `backend/`:

1. Ensure Python venv exists:
   - `python -m venv venv`
2. Install:
   - `venv/Scripts/python -m pip install -r requirements.txt`
3. Migrate:
   - `venv/Scripts/python manage.py migrate`
4. Seed demo lookup tables + factors + users:
   - `venv/Scripts/python manage.py seed_demo`
5. Run:
   - `venv/Scripts/python manage.py runserver`

API base (default): `http://localhost:8000`

## Frontend (React)

From `frontend/`:

1. Install:
   - `npm install`
2. Dev:
   - `npm run dev`

If the backend is not on `http://localhost:8000`, set:
- `VITE_API_BASE_URL` (e.g. `http://localhost:8001`)

## Ingestion API (quick map)

- `POST /api/ingestion/ingest/sap/`
- `POST /api/ingestion/ingest/utility/`
- `POST /api/ingestion/ingest/travel/`

All require:
- `tenant_id` (form field)
- `file` (multipart form upload)

## Review API (quick map)

- `GET /api/review/batches/{batch_id}/rows/?review_state=PENDING`
- `POST /api/review/rows/{row_id}/approve/`
- `POST /api/review/rows/{row_id}/reject/`

## Deploy to Render (one URL for API + UI)

See **[DEPLOY_RENDER.md](DEPLOY_RENDER.md)** for step-by-step instructions.

Quick version:
1. Push repo to GitHub
2. Render → **New Blueprint** → select repo → Apply
3. Use the `https://....onrender.com` URL in your submission

Demo login on production: `analyst@demo.co` / `Breathe123!`

