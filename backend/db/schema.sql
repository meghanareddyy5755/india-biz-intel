-- =============================================================================
-- India Business Directory, Enrichment & Export Platform
-- Production Schema: PostgreSQL 16/17 + PostGIS + pg_trgm
-- =============================================================================
-- Apply on Neon / Supabase / self-hosted PostgreSQL:
--   psql "$DATABASE_URL" -f backend/db/schema.sql
--
-- Compliance Guarantees:
--   1. Zero Google Maps scraped fields. google_place_id is nullable and strictly
--      reserved for future licensed Google Places API integration only.
--   2. Overture Maps (CDLA-Permissive-2.0) and OpenStreetMap (ODbL-1.0) are
--      stored in SEPARATE raw tables so licenses never mix improperly.
--   3. Every contact channel carries its own source, source_url, last_checked_at.
--   4. suppression_list is checked on every ingest, search, and export.
--   5. export_logs provides an immutable audit trail of every XLSX/CSV export.
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- -----------------------------------------------------------------------------
-- 1. Raw Source Table: Overture Maps Places (CDLA-Permissive-2.0)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS raw_overture_places (
    id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    overture_id         TEXT NOT NULL UNIQUE,
    release_version     TEXT NOT NULL,
    license_name        TEXT NOT NULL DEFAULT 'CDLA-Permissive-2.0',
    license_url         TEXT NOT NULL DEFAULT 'https://cdla.dev/permissive-2-0/',
    attribution_text    TEXT NOT NULL DEFAULT 'Overture Maps Foundation',
    name                TEXT NOT NULL,
    primary_category    TEXT,
    basic_category      TEXT,
    taxonomy_hierarchy  JSONB NOT NULL DEFAULT '[]'::jsonb,
    alternate_categories JSONB NOT NULL DEFAULT '[]'::jsonb,
    confidence          DOUBLE PRECISION,
    operating_status    TEXT,
    address_freeform    TEXT,
    locality            TEXT,
    city                TEXT,
    state               TEXT,
    postcode            TEXT,
    country             TEXT NOT NULL DEFAULT 'IN',
    phones              JSONB NOT NULL DEFAULT '[]'::jsonb,
    websites            JSONB NOT NULL DEFAULT '[]'::jsonb,
    socials             JSONB NOT NULL DEFAULT '[]'::jsonb,
    emails              JSONB NOT NULL DEFAULT '[]'::jsonb,
    sources             JSONB NOT NULL DEFAULT '[]'::jsonb,
    latitude            DOUBLE PRECISION,
    longitude           DOUBLE PRECISION,
    geom                GEOGRAPHY(POINT, 4326),
    raw_payload         JSONB NOT NULL DEFAULT '{}'::jsonb,
    ingested_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_checked_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS raw_overture_places_geom_gix
    ON raw_overture_places USING GIST (geom);

CREATE INDEX IF NOT EXISTS raw_overture_places_city_cat_idx
    ON raw_overture_places (city, primary_category);

CREATE INDEX IF NOT EXISTS raw_overture_places_name_trgm_idx
    ON raw_overture_places USING GIN (name gin_trgm_ops);

-- -----------------------------------------------------------------------------
-- 2. Raw Source Table: OpenStreetMap Places (ODbL-1.0 — SEPARATE TABLE)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS raw_osm_places (
    id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    osm_type            TEXT NOT NULL CHECK (osm_type IN ('node', 'way', 'relation')),
    osm_id              BIGINT NOT NULL,
    osm_composite_id    TEXT GENERATED ALWAYS AS (osm_type || '/' || osm_id::TEXT) STORED,
    license_name        TEXT NOT NULL DEFAULT 'ODbL-1.0',
    license_url         TEXT NOT NULL DEFAULT 'https://opendatacommons.org/licenses/odbl/1-0/',
    attribution_text    TEXT NOT NULL DEFAULT '© OpenStreetMap contributors',
    name                TEXT NOT NULL,
    osm_category_tag    TEXT,
    mapped_category     TEXT,
    address_freeform    TEXT,
    locality            TEXT,
    city                TEXT,
    state               TEXT,
    postcode            TEXT,
    phones              JSONB NOT NULL DEFAULT '[]'::jsonb,
    whatsapp_raw        TEXT,
    websites            JSONB NOT NULL DEFAULT '[]'::jsonb,
    emails              JSONB NOT NULL DEFAULT '[]'::jsonb,
    tags                JSONB NOT NULL DEFAULT '{}'::jsonb,
    latitude            DOUBLE PRECISION,
    longitude           DOUBLE PRECISION,
    geom                GEOGRAPHY(POINT, 4326),
    osm_timestamp       TIMESTAMPTZ,
    ingested_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_checked_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (osm_type, osm_id)
);

CREATE INDEX IF NOT EXISTS raw_osm_places_geom_gix
    ON raw_osm_places USING GIST (geom);

CREATE INDEX IF NOT EXISTS raw_osm_places_city_cat_idx
    ON raw_osm_places (city, mapped_category);

CREATE INDEX IF NOT EXISTS raw_osm_places_name_trgm_idx
    ON raw_osm_places USING GIN (name gin_trgm_ops);

-- -----------------------------------------------------------------------------
-- 2b. Raw Source Table: Foursquare OS Places (Apache-2.0 — SEPARATE TABLE)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS raw_foursquare_places (
    id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    fsq_place_id        TEXT NOT NULL UNIQUE,
    release_date        TEXT NOT NULL,
    license_name        TEXT NOT NULL DEFAULT 'Apache-2.0',
    license_url         TEXT NOT NULL DEFAULT 'https://www.apache.org/licenses/LICENSE-2.0',
    attribution_text    TEXT NOT NULL DEFAULT 'Foursquare Open Source Places',
    name                TEXT NOT NULL,
    fsq_category_labels JSONB NOT NULL DEFAULT '[]'::jsonb,
    mapped_category     TEXT,
    address             TEXT,
    locality            TEXT,
    city                TEXT,
    state               TEXT,
    postcode            TEXT,
    country             TEXT NOT NULL DEFAULT 'IN',
    tel                 TEXT,
    website             TEXT,
    email               TEXT,
    latitude            DOUBLE PRECISION,
    longitude           DOUBLE PRECISION,
    geom                GEOGRAPHY(POINT, 4326),
    date_refreshed      TEXT,
    raw_payload         JSONB NOT NULL DEFAULT '{}'::jsonb,
    ingested_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_checked_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS raw_foursquare_places_geom_gix
    ON raw_foursquare_places USING GIST (geom);

CREATE INDEX IF NOT EXISTS raw_foursquare_places_city_cat_idx
    ON raw_foursquare_places (city, mapped_category);

-- -----------------------------------------------------------------------------
-- 3. Normalized Directory Table: businesses (Provider-Independent Core)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS businesses (
    id                      BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    business_name           TEXT NOT NULL,
    normalized_name         TEXT NOT NULL,
    category                TEXT NOT NULL,
    sub_category            TEXT,
    complete_address        TEXT,
    locality                TEXT,
    city                    TEXT NOT NULL,
    state                   TEXT NOT NULL,
    pin_code                TEXT,
    country                 TEXT NOT NULL DEFAULT 'IN',
    latitude                DOUBLE PRECISION,
    longitude               DOUBLE PRECISION,
    geom                    GEOGRAPHY(POINT, 4326),

    -- Listed Business Phone (strictly business-only, stored as text to preserve +91)
    phone_e164              TEXT,
    phone_source            TEXT,
    phone_source_url        TEXT,
    phone_last_checked_at   TIMESTAMPTZ,

    -- Listed Business WhatsApp (only from genuine wa.me / OSM contact:whatsapp)
    whatsapp_e164           TEXT,
    whatsapp_source         TEXT,
    whatsapp_source_url     TEXT,
    whatsapp_last_checked_at TIMESTAMPTZ,

    -- Listed Business Email
    email                   TEXT,
    email_source            TEXT,
    email_source_url        TEXT,
    email_last_checked_at   TIMESTAMPTZ,

    -- Official Website
    website_url             TEXT,
    website_domain          TEXT,
    website_source          TEXT,
    website_source_url      TEXT,
    website_last_checked_at TIMESTAMPTZ,

    -- Provenance & License Tracking
    primary_source          TEXT NOT NULL,
    source_license          TEXT NOT NULL,
    attribution_text        TEXT NOT NULL,
    contains_osm_odbl       BOOLEAN NOT NULL DEFAULT FALSE,
    overture_record_id      BIGINT REFERENCES raw_overture_places(id) ON DELETE SET NULL,
    osm_record_id           BIGINT REFERENCES raw_osm_places(id) ON DELETE SET NULL,
    foursquare_record_id    BIGINT REFERENCES raw_foursquare_places(id) ON DELETE SET NULL,
    source_refs             JSONB NOT NULL DEFAULT '[]'::jsonb,

    -- Strictly nullable placeholder for future licensed Google Places API adapter ONLY
    google_place_id         TEXT UNIQUE,

    -- Verification & Licensed-Only Ratings (never scraped from Google Maps)
    is_contact_verified     BOOLEAN NOT NULL DEFAULT FALSE,
    last_verified_at        TIMESTAMPTZ,
    licensed_rating         DOUBLE PRECISION,
    licensed_review_count   INTEGER,
    licensed_rating_source  TEXT,

    -- Compliance & Lifecycle
    is_suppressed           BOOLEAN NOT NULL DEFAULT FALSE,
    suppressed_at           TIMESTAMPTZ,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS businesses_geom_gix
    ON businesses USING GIST (geom)
    WHERE is_suppressed = FALSE;

CREATE INDEX IF NOT EXISTS businesses_name_trgm_idx
    ON businesses USING GIN (business_name gin_trgm_ops);

CREATE INDEX IF NOT EXISTS businesses_address_trgm_idx
    ON businesses USING GIN (complete_address gin_trgm_ops);

CREATE INDEX IF NOT EXISTS businesses_city_category_active_idx
    ON businesses (city, category)
    WHERE is_suppressed = FALSE;

CREATE INDEX IF NOT EXISTS businesses_locality_active_idx
    ON businesses (locality)
    WHERE is_suppressed = FALSE;

CREATE INDEX IF NOT EXISTS businesses_state_pin_active_idx
    ON businesses (state, pin_code)
    WHERE is_suppressed = FALSE;

CREATE INDEX IF NOT EXISTS businesses_contact_flags_active_idx
    ON businesses ((website_url IS NOT NULL), (phone_e164 IS NOT NULL), (whatsapp_e164 IS NOT NULL))
    WHERE is_suppressed = FALSE;

CREATE INDEX IF NOT EXISTS businesses_last_verified_idx
    ON businesses (last_verified_at DESC NULLS LAST)
    WHERE is_suppressed = FALSE;

CREATE INDEX IF NOT EXISTS businesses_phone_idx
    ON businesses (phone_e164)
    WHERE phone_e164 IS NOT NULL;

CREATE INDEX IF NOT EXISTS businesses_website_domain_idx
    ON businesses (website_domain)
    WHERE website_domain IS NOT NULL;

CREATE INDEX IF NOT EXISTS businesses_overture_fk_idx
    ON businesses (overture_record_id)
    WHERE overture_record_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS businesses_osm_fk_idx
    ON businesses (osm_record_id)
    WHERE osm_record_id IS NOT NULL;

-- -----------------------------------------------------------------------------
-- 4. Compliance Table: removal_requests (Public Opt-Out Submissions)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS removal_requests (
    id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    business_id         BIGINT REFERENCES businesses(id) ON DELETE SET NULL,
    business_name       TEXT,
    city                TEXT,
    phone_e164          TEXT,
    website_domain      TEXT,
    email               TEXT,
    requester_name      TEXT,
    requester_email     TEXT,
    requester_role      TEXT,
    reason              TEXT NOT NULL,
    status              TEXT NOT NULL DEFAULT 'received'
                        CHECK (status IN ('received', 'verified_suppressed', 'rejected')),
    processed_at        TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS removal_requests_status_idx
    ON removal_requests (status, created_at DESC);

CREATE INDEX IF NOT EXISTS removal_requests_business_id_idx
    ON removal_requests (business_id)
    WHERE business_id IS NOT NULL;

-- -----------------------------------------------------------------------------
-- 5. Compliance Table: suppression_list (Checked on Every Ingest & Export)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS suppression_list (
    id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    match_type          TEXT NOT NULL CHECK (
                            match_type IN (
                                'phone',
                                'whatsapp',
                                'email',
                                'website_domain',
                                'source_id',
                                'business_name_city',
                                'business_id'
                            )
                        ),
    match_value         TEXT NOT NULL,
    reason              TEXT NOT NULL,
    requested_by        TEXT,
    removal_request_id  BIGINT REFERENCES removal_requests(id) ON DELETE SET NULL,
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (match_type, match_value)
);

CREATE INDEX IF NOT EXISTS suppression_list_active_lookup_idx
    ON suppression_list (match_type, match_value)
    WHERE is_active = TRUE;

-- -----------------------------------------------------------------------------
-- 6. Multi-Tenant SaaS: workspaces, workspace_members, export_logs, credit_ledger
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS workspaces (
    id                          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    slug                        TEXT NOT NULL UNIQUE,
    name                        TEXT NOT NULL,
    clerk_org_id                TEXT UNIQUE,
    plan_tier                   TEXT NOT NULL DEFAULT 'free'
                                CHECK (plan_tier IN ('free', 'pro', 'enterprise')),
    monthly_credit_allowance    INTEGER NOT NULL DEFAULT 100 CHECK (monthly_credit_allowance >= 0),
    created_at                  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at                  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS workspace_members (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    workspace_id    BIGINT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    clerk_user_id   TEXT NOT NULL,
    email           TEXT,
    role            TEXT NOT NULL DEFAULT 'member'
                    CHECK (role IN ('owner', 'admin', 'member')),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (workspace_id, clerk_user_id)
);

CREATE INDEX IF NOT EXISTS workspace_members_user_idx
    ON workspace_members (clerk_user_id);

-- -----------------------------------------------------------------------------
-- 7. Audit Table: export_logs (Every XLSX / CSV Export Logged, Workspace-Scoped)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS export_logs (
    id                          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    workspace_id                BIGINT REFERENCES workspaces(id) ON DELETE SET NULL,
    export_format               TEXT NOT NULL CHECK (export_format IN ('xlsx', 'csv')),
    requested_by                TEXT NOT NULL DEFAULT 'anonymous',
    filters_applied             JSONB NOT NULL DEFAULT '{}'::jsonb,
    sort_by                     TEXT,
    sort_order                  TEXT,
    row_count                   INTEGER NOT NULL DEFAULT 0,
    suppressed_excluded_count   INTEGER NOT NULL DEFAULT 0,
    included_sources            JSONB NOT NULL DEFAULT '[]'::jsonb,
    file_sha256                 TEXT NOT NULL,
    file_size_bytes             INTEGER NOT NULL DEFAULT 0,
    created_at                  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS export_logs_created_at_idx
    ON export_logs (created_at DESC);

CREATE INDEX IF NOT EXISTS export_logs_workspace_created_idx
    ON export_logs (workspace_id, created_at DESC);

CREATE TABLE IF NOT EXISTS credit_ledger (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    workspace_id    BIGINT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    delta           INTEGER NOT NULL CHECK (delta <> 0),
    balance_after   INTEGER NOT NULL,
    entry_type      TEXT NOT NULL
                    CHECK (entry_type IN ('monthly_grant', 'export_deduction', 'manual_adjustment', 'refund')),
    description     TEXT NOT NULL,
    export_log_id   BIGINT REFERENCES export_logs(id) ON DELETE SET NULL,
    actor_user_id   TEXT,
    billing_period  TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS credit_ledger_workspace_created_idx
    ON credit_ledger (workspace_id, created_at DESC);

CREATE INDEX IF NOT EXISTS credit_ledger_workspace_period_idx
    ON credit_ledger (workspace_id, billing_period, entry_type);

-- -----------------------------------------------------------------------------
-- 7. Postgres-Native Job Queue: background_jobs (FOR UPDATE SKIP LOCKED)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS background_jobs (
    id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    queue_name          TEXT NOT NULL DEFAULT 'default',
    job_type            TEXT NOT NULL,
    payload             JSONB NOT NULL DEFAULT '{}'::jsonb,
    status              TEXT NOT NULL DEFAULT 'pending'
                        CHECK (status IN ('pending', 'running', 'completed', 'failed', 'dead')),
    priority            INTEGER NOT NULL DEFAULT 100,
    attempts            INTEGER NOT NULL DEFAULT 0,
    max_attempts        INTEGER NOT NULL DEFAULT 3,
    run_after           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    locked_at           TIMESTAMPTZ,
    locked_by           TEXT,
    last_error          TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS background_jobs_poll_idx
    ON background_jobs (queue_name, priority ASC, run_after ASC, id ASC)
    WHERE status = 'pending';

-- -----------------------------------------------------------------------------
-- Trigger Helper: keep businesses.geom & updated_at synced on PostgreSQL
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION set_point_geom_from_lat_lon()
RETURNS TRIGGER AS $$
BEGIN
    IF NEW.latitude IS NOT NULL AND NEW.longitude IS NOT NULL THEN
        NEW.geom := ST_SetSRID(ST_MakePoint(NEW.longitude, NEW.latitude), 4326)::geography;
    ELSE
        NEW.geom := NULL;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_raw_overture_geom ON raw_overture_places;
CREATE TRIGGER trg_raw_overture_geom
    BEFORE INSERT OR UPDATE OF latitude, longitude ON raw_overture_places
    FOR EACH ROW EXECUTE FUNCTION set_point_geom_from_lat_lon();

DROP TRIGGER IF EXISTS trg_raw_osm_geom ON raw_osm_places;
CREATE TRIGGER trg_raw_osm_geom
    BEFORE INSERT OR UPDATE OF latitude, longitude ON raw_osm_places
    FOR EACH ROW EXECUTE FUNCTION set_point_geom_from_lat_lon();

DROP TRIGGER IF EXISTS trg_businesses_geom ON businesses;
CREATE TRIGGER trg_businesses_geom
    BEFORE INSERT OR UPDATE OF latitude, longitude ON businesses
    FOR EACH ROW EXECUTE FUNCTION set_point_geom_from_lat_lon();

CREATE OR REPLACE FUNCTION set_updated_at_now()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at := NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_businesses_updated_at ON businesses;
CREATE TRIGGER trg_businesses_updated_at
    BEFORE UPDATE ON businesses
    FOR EACH ROW EXECUTE FUNCTION set_updated_at_now();

DROP TRIGGER IF EXISTS trg_background_jobs_updated_at ON background_jobs;
CREATE TRIGGER trg_background_jobs_updated_at
    BEFORE UPDATE ON background_jobs
    FOR EACH ROW EXECUTE FUNCTION set_updated_at_now();
