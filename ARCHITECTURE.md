# India Business Directory, Enrichment & Export Platform — Architecture (₹0-First)

## 1. High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                       Open & Compliant Data Sources                      │
│  ┌────────────────────────────────┐  ┌───────────────────────────────┐  │
│  │ Overture Maps Places (S3)      │  │ OpenStreetMap Overpass API    │  │
│  │ GeoParquet via DuckDB httpfs   │  │ HTTP POST (polite User-Agent) │  │
│  │ License: CDLA-Permissive-2.0   │  │ License: ODbL-1.0             │  │
│  └───────────────┬────────────────┘  └──────────────┬────────────────┘  │
└──────────────────┼──────────────────────────────────┼───────────────────┘
                   ▼                                  ▼
      ┌────────────────────────┐         ┌─────────────────────────┐
      │ raw_overture_places    │         │ raw_osm_places          │
      │ (Separate source tbl)  │         │ (Separate ODbL tbl)     │
      └───────────┬────────────┘         └────────────┬────────────┘
                  │                                   │
                  └────────────────┬──────────────────┘
                                   ▼
           ┌──────────────────────────────────────────────┐
           │ Normalization + Suppression + Deduplication  │
           │  • Indian phone E.164 (+91 text-safe)        │
           │  • WhatsApp URL extraction (wa.me only)      │
           │  • suppression_list check on every record    │
           │  • Spatial + phone + domain + name dedup     │
           │  • Per-field provenance & ODbL flag tracking │
           └───────────────────────┬──────────────────────┘
                                   ▼
           ┌──────────────────────────────────────────────┐
           │ PostgreSQL 16/17 + PostGIS + pg_trgm         │
           │  • businesses (normalized directory)         │
           │  • suppression_list                          │
           │  • removal_requests                          │
           │  • export_logs (SHA-256 audit trail)         │
           │  • background_jobs (FOR UPDATE SKIP LOCKED)  │
           └───────────────────────┬──────────────────────┘
                                   ▼
           ┌──────────────────────────────────────────────┐
           │ FastAPI v1 REST API & Export Engine          │
           │  • /api/v1/businesses  (SQL filter/sort/geo) │
           │  • /api/v1/exports/xlsx & /csv               │
           │    (XlsxWriter, text +91, formula-injection  │
           │     escaping, frozen headers, auto-filters)  │
           │  • /api/v1/compliance/removal-requests       │
           │  • /api/v1/compliance/suppression-list       │
           └──────────────────────────────────────────────┘
```

*(Phase 2 adds `robots.txt`-compliant website enrichment workers consuming `background_jobs`. Phase 3 adds the Next.js + shadcn/ui + TanStack Table + MapLibre GL JS frontend and Gemini NL-to-filter bar. Phase 4 adds multi-tenancy, Clerk auth, credit metering, and Docker/cloud deployment.)*

---

## 2. Mandatory Legal, Data & Compliance Guarantees

1. **Zero Google Maps Scraping:** No scraping, parsing, or storage of Google Maps listings, ratings, reviews, or contacts. The `businesses.google_place_id` column is strictly nullable and reserved exclusively for future licensed Google Places API integration.
2. **License Separation:**
   - **Overture Maps** records live in `raw_overture_places` (`CDLA-Permissive-2.0`).
   - **OpenStreetMap** records live in `raw_osm_places` (`ODbL-1.0`, `© OpenStreetMap contributors`).
   - Whenever an OSM record creates or contributes to a row in `businesses`, `contains_osm_odbl = TRUE` and explicit ODbL attribution is stored and emitted in exports (`Attribution & Export Info` sheet).
   - Callers can pass `exclude_odbl=true` to exclude OSM-derived rows if a downstream workflow requires non-ODbL output.
3. **Provider-Independent Adapters:** All ingestion flows through `backend/adapters/base.py` (`SourceAdapter` -> `CanonicalPlace`). Licensed commercial providers can be added as new adapters without modifying core tables.
4. **Business-Only Contacts & Per-Field Provenance:**
   - Every contact channel (`phone`, `whatsapp`, `email`, `website`) tracks its own `*_source`, `*_source_url`, and `*_last_checked_at`.
   - Missing fields stay `NULL` — never invented or guessed.
   - WhatsApp numbers are only populated when explicitly published (`wa.me` / `api.whatsapp.com` links or OSM `contact:whatsapp` tag).
5. **Opt-Out / Suppression & Auditability:**
   - Public `POST /api/v1/compliance/removal-requests` persists the opt-out request, writes matching rules to `suppression_list`, and immediately flags matching `businesses.is_suppressed = TRUE`.
   - `suppression_list` is checked during **both** ingestion and every search/export query.
   - Every XLSX/CSV export writes an immutable record to `export_logs` including applied filters, row count, suppressed rows excluded, included sources, file size, and SHA-256 checksum.
6. **Spreadsheet Security (Formula-Injection Escaping):**
   - Leading `=`, `+`, `-`, `@`, `\t`, `\r` (including after leading whitespace) are prefixed with `'` in CSV and unsafe XLSX text cells.
   - Valid `+91...` phone and WhatsApp numbers in XLSX are written strictly as string cells (`write_string` with `num_format='@'`) so Excel preserves `+91` without scientific notation or formula interpretation. In CSV, `+91...` is escaped as `'+91...`.

---

## 3. Queue Design (Redis/Celery Ready)

`backend/queue/interface.py` defines `JobQueue(ABC)` (`enqueue`, `claim_next`, `complete`, `fail`).
- **MVP (`PostgresJobQueue`)**: Uses PostgreSQL `SELECT ... FOR UPDATE SKIP LOCKED` against `background_jobs` (₹0 extra infrastructure).
- **Scale**: Swap in a Redis/Celery implementation of `JobQueue` without changing callers.

---

## 4. Database Portability

- **Primary (Production / Free Tier):** PostgreSQL 16/17 + PostGIS + `pg_trgm` on **Neon** or **Supabase** free tier. Apply [`backend/db/schema.sql`](backend/db/schema.sql).
- **Zero-Setup Local Dev / Phase 1 Tests:** SQLite (`sqlite:///./data/india_biz_intel.db`) is supported automatically via SQLAlchemy dialect-aware types and bounding-box + Haversine radius fallback.

---

## 5. Module Layout

```
india-biz-intel/
├── ARCHITECTURE.md
├── .env.example
├── requirements.txt
├── backend/
│   ├── config.py
│   ├── main.py                  # FastAPI entrypoint
│   ├── db/
│   │   ├── schema.sql           # Production PostgreSQL + PostGIS + pg_trgm DDL
│   │   ├── models.py            # SQLAlchemy 2.0 ORM models
│   │   └── session.py           # Engine, SessionLocal, get_db, init_db
│   ├── queue/
│   │   ├── interface.py         # Abstract JobQueue interface
│   │   └── postgres_queue.py    # FOR UPDATE SKIP LOCKED implementation
│   ├── adapters/
│   │   ├── base.py              # SourceAdapter ABC + CanonicalPlace
│   │   ├── locations.py         # Configurable Indian city/locality bboxes & categories
│   │   ├── overture.py          # DuckDB S3 GeoParquet adapter (schema-adaptive)
│   │   └── osm.py               # OpenStreetMap Overpass API adapter (ODbL)
│   ├── services/
│   │   ├── normalization.py     # Indian phone, WhatsApp, URL, PIN, locality, geo
│   │   ├── suppression.py       # Suppression list & removal request service
│   │   ├── deduplication.py     # Spatial/phone/domain/fuzzy dedup & provenance merge
│   │   ├── ingestion.py         # Pipeline orchestrator + Data Quality Report
│   │   └── search.py            # DB-level filtering, sorting & PostGIS/Haversine geo
│   ├── exports/
│   │   └── exporter.py          # Formula-safe styled XLSX (XlsxWriter) & CSV + audit log
│   ├── models/
│   │   └── schemas.py           # Pydantic v2 API request/response schemas
│   ├── api/
│   │   ├── businesses.py        # GET /api/v1/businesses, /{id}
│   │   ├── exports.py           # GET /api/v1/exports/xlsx, /csv, /logs
│   │   └── compliance.py        # POST/GET removal-requests, suppression-list
│   ├── cli/
│   │   └── ingest.py            # CLI runner printing Data Quality Report
│   ├── enrichment/              # Phase 2 placeholder
│   └── tests/                   # Automated pytest suite
└── frontend/                    # Phase 3 placeholder
```

---

## 6. Windows PowerShell Quickstart (Phase 1)

```powershell
# 1. Create virtual environment & install dependencies (avoid global pip)
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2. Configure environment
Copy-Item .env.example .env

# 3. (Optional — when using Neon/Supabase Postgres) apply schema.sql:
# psql "$env:DATABASE_URL" -f backend/db/schema.sql

# 4. Run live ingestion for Hyderabad Cafés & Gyms (prints Data Quality Report)
.\.venv\Scripts\python.exe -m backend.cli.ingest --city hyderabad --categories cafe gym

# 4b. Re-normalize existing localities using official Hyderabad PIN-code fallback map
.\.venv\Scripts\python.exe -m backend.cli.renormalize --city Hyderabad

# 4c. Phase 2 — Run robots.txt-compliant website enrichment worker (first 50 distinct domains)
.\.venv\Scripts\python.exe -m backend.cli.enrich --city Hyderabad --limit 50

# Examples for other Indian locations (fully configurable):
# .\.venv\Scripts\python.exe -m backend.cli.ingest --city kokapet --categories cafe gym
# .\.venv\Scripts\python.exe -m backend.cli.ingest --city warangal --categories cafe gym
# .\.venv\Scripts\python.exe -m backend.cli.ingest --city chennai --categories cafe gym

# 5. Run automated pytest suite
.\.venv\Scripts\python.exe -m pytest -v backend/tests

# 6. Start FastAPI server (Swagger UI at http://127.0.0.1:8000/docs)
.\.venv\Scripts\uvicorn.exe backend.main:app --reload --port 8000

# 7. Start Next.js Frontend Dashboard (http://localhost:3000)
#    Note: use npm.cmd on Windows if PowerShell script execution policy blocks npm.ps1
npm.cmd --prefix frontend run dev
```
