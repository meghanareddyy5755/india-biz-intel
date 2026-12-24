# ₹0 Cloud Deployment Guide — Neon + Render + Vercel

Deploy the full **India Business Directory, Enrichment & Export Platform** on free tiers:

| Layer | Provider (₹0 Tier) | Purpose |
| --- | --- | --- |
| **Database** | [Neon](https://neon.tech) Free Tier | PostgreSQL 17 + PostGIS + `pg_trgm` |
| **Backend API** | [Render](https://render.com) Free Tier (Docker) | FastAPI + DuckDB + XlsxWriter + Auth/Credits |
| **Frontend UI** | [Vercel](https://vercel.com) Hobby Tier | Next.js 15 + TanStack Table + MapLibre GL JS |
| **Auth** | [Clerk](https://clerk.com) Free Tier | Organizations / Users / RS256 JWTs |
| **AI Filter** | Google AI Studio Free Tier | Gemini NL-to-filter JSON (`GEMINI_API_KEY`) |

---

## Step A — Provision Neon PostgreSQL & Apply Schema

1. Create a free project on **Neon** (region: **AWS Asia Pacific — Singapore `ap-southeast-1`** for lowest India latency).
2. Copy the **pooled/direct connection string** (replace `postgresql://` with `postgresql+psycopg://` for SQLAlchemy `psycopg` v3).
3. Apply [`backend/db/schema.sql`](backend/db/schema.sql) in the **Neon SQL Editor** (or via `psql`):
   ```powershell
   psql "postgresql://USER:PASSWORD@HOST/neondb?sslmode=require" -f backend/db/schema.sql
   ```
   This enables `postgis` and `pg_trgm`, and creates:
   `raw_overture_places`, `raw_osm_places`, `businesses`, `removal_requests`, `suppression_list`, `workspaces`, `workspace_members`, `export_logs`, `credit_ledger`, and `background_jobs`.
4. Seed initial open data directly into Neon from your workstation (optional):
   ```powershell
   $env:DATABASE_URL = "postgresql+psycopg://USER:PASSWORD@HOST/neondb?sslmode=require"
   .\.venv\Scripts\python.exe -m backend.cli.ingest --city hyderabad --categories cafe gym
   .\.venv\Scripts\python.exe -m backend.cli.ingest --city chennai --categories gym
   .\.venv\Scripts\python.exe -m backend.cli.ingest --city warangal --categories clinic
   .\.venv\Scripts\python.exe -m backend.cli.renormalize --city Hyderabad
   ```

---

## Step B — Set Up Clerk Authentication (Optional for MVP, Recommended for SaaS)

1. Create a free application on **Clerk** (enable **Organizations** if offering team workspaces).
2. Copy from **API Keys**:
   - `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` (`pk_test_...` / `pk_live_...`)
   - `CLERK_SECRET_KEY` (`sk_test_...` / `sk_live_...`)
   - **Frontend API URL / Issuer**: `https://<your-clerk-domain>`
   - **JWKS URL**: `https://<your-clerk-domain>/.well-known/jwks.json`

*(To test in the cloud without Clerk keys first, set `AUTH_MODE=dev_bypass` on Render and `NEXT_PUBLIC_AUTH_MODE=dev_bypass` on Vercel.)*

---

## Step C — Deploy FastAPI Backend to Render Free Tier

1. Push this repository to GitHub.
2. In **Render Dashboard**, choose **New → Blueprint** and select this repository. Render automatically detects [`render.yaml`](render.yaml) and [`Dockerfile`](Dockerfile).
3. Fill in the prompted environment variables:
   - `DATABASE_URL` = `postgresql+psycopg://USER:PASSWORD@HOST/neondb?sslmode=require`
   - `AUTH_MODE` = `clerk` *(or `dev_bypass` for key-free MVP preview)*
   - `CLERK_JWKS_URL` = `https://<your-clerk-domain>/.well-known/jwks.json`
   - `CLERK_ISSUER` = `https://<your-clerk-domain>`
   - `CLERK_AUDIENCE` = *(optional — leave blank unless custom JWT template sets `aud`)*
   - `CORS_ORIGINS` = `https://<your-app>.vercel.app,http://localhost:3000`
   - `GEMINI_API_KEY` = *(optional free-tier Google AI Studio key)*
   - `OVERTURE_RELEASE` = `latest`
   - `DEFAULT_FREE_MONTHLY_CREDITS` = `100`
   - `EXPORT_ROWS_PER_CREDIT` = `100`
4. Wait for deploy and verify:
   `https://<your-render-service>.onrender.com/health` → `{"status":"ok","db_dialect":"postgresql","auth_mode":"clerk","phase":"4"}`

---

## Step D — Deploy Next.js Frontend to Vercel Hobby Tier

1. In **Vercel**, import the same GitHub repository.
2. Set **Root Directory** to `frontend`.
3. Add Environment Variables:
   - `NEXT_PUBLIC_API_URL` = `https://<your-render-service>.onrender.com`
   - `NEXT_PUBLIC_AUTH_MODE` = `clerk` *(or `dev_bypass`)*
   - `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` = `pk_...`
   - `CLERK_SECRET_KEY` = `sk_...`
4. Deploy.
5. Return to **Render** and confirm `CORS_ORIGINS` includes your exact Vercel production URL (no trailing slash).

---

## Step E — Post-Deploy Verification Checklist

- [ ] `/health` returns `db_dialect: "postgresql"`
- [ ] Directory loads Hyderabad, Kokapet, Chennai, and Warangal records
- [ ] Map View renders free OpenFreeMap / © OpenStreetMap tiles (no paid API keys)
- [ ] AI Natural-Language filter returns structured JSON filters (Gemini or deterministic fallback)
- [ ] Navbar shows `100 / 100 credits` for a new workspace
- [ ] Exporting XLSX/CSV deducts credits, updates navbar balance, and creates a workspace-scoped row in `export_logs`
- [ ] Exhausting credits returns HTTP `402 Payment Required`
- [ ] `/removal-request` immediately suppresses matching listings from search & exports
