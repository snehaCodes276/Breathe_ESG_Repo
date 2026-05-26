# Deploy to Render (one live URL)

This deploys **backend + frontend together** on a single Render web service, with a free Postgres database.

Your live app will look like: `https://breathe-esg-xxxx.onrender.com`

---

## Before you start

1. Push this project to **GitHub** (public or private).
2. Create a free account at [https://render.com](https://render.com).

---

## Option A — Blueprint (recommended, easiest)

1. On Render, click **New +** → **Blueprint**.
2. Connect your GitHub account and select the `sneha_breathe` repository.
3. Render reads `render.yaml` and creates:
   - **Postgres** database `breathe-db`
   - **Web service** `breathe-esg`
4. Click **Apply**.
5. Wait for the first deploy (~5–10 minutes).  
   - Build runs `build.sh` (installs frontend + backend, builds React, collects static files).  
   - Pre-deploy runs migrations + `seed_demo` (demo users/factors).
6. Open the web service URL from the Render dashboard.

### Demo login (same as local)

- `analyst@demo.co` / `Breathe123!`
- Tenant: **Breathe DemoCo**

Upload CSVs from the `sample_data/` folder in your repo (download from GitHub if needed).

---

## Option B — Manual web service (if Blueprint fails)

1. **New +** → **PostgreSQL** → name `breathe-db` → Create.
2. **New +** → **Web Service** → connect repo.
3. Settings:
   - **Root Directory**: leave blank (repo root)
   - **Runtime**: Python 3
   - **Build Command**: `chmod +x build.sh && ./build.sh`
   - **Start Command**: `cd backend && gunicorn breathe_api.wsgi:application --bind 0.0.0.0:$PORT`
   - **Pre-Deploy Command**: `cd backend && python manage.py migrate && python manage.py seed_demo`
4. **Environment variables**:
   - `RENDER` = `true`
   - `DEBUG` = `false`
   - `SECRET_KEY` = (Generate or paste a long random string)
   - `DATABASE_URL` = (Internal Database URL from the Postgres service)
5. Deploy.

---

## After deploy — what to put in your submission email

- **GitHub repo link**
- **Live app URL** (from Render → breathe-esg → URL)
- **Login**: `analyst@demo.co` / `Breathe123!`
- Invite reviewers: `saurav@breatheesg.com`, `rahul@breatheesg.com`, `shivang@breatheesg.com`

---

## Notes (honest tradeoffs)

- **Free tier** services sleep after inactivity; first load may take ~30s.
- Uploaded CSV files on free disk are **not durable** across redeploys (Postgres data for rows *is* kept).
- For a production client, you’d use S3 for raw files and a paid Render plan.

---

## Troubleshooting

| Problem | Fix |
|--------|-----|
| Build fails on `npm ci` | Ensure `frontend/package-lock.json` is committed to GitHub |
| 502 / app won’t start | Check Render logs; confirm `DATABASE_URL` is set |
| Login works locally but not on Render | Re-run deploy; `seed_demo` runs on pre-deploy |
| Blank page at `/` | Build failed to produce `frontend/dist` — check build logs |
