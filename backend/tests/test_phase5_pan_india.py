from pathlib import Path

import duckdb
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.adapters.locations import (
    ALL_INDIAN_STATE_NAMES,
    INDIA_STATES_AND_UTS,
    REGION_PRESETS,
    resolve_region,
    resolve_state,
)
from backend.adapters.overture import OverturePlacesAdapter
from backend.db.models import Business
from backend.services.ingestion import IngestionPipeline
from backend.services.nl_filter import parse_deterministic_nl_filter
from backend.services.suppression import SuppressionService


def test_all_28_states_8_uts_and_50_plus_cities() -> None:
    assert len(INDIA_STATES_AND_UTS) == 36
    assert sum(1 for s in INDIA_STATES_AND_UTS.values() if not s.is_ut) == 28
    assert sum(1 for s in INDIA_STATES_AND_UTS.values() if s.is_ut) == 8
    assert len(ALL_INDIAN_STATE_NAMES) == 36
    assert len(REGION_PRESETS) >= 50

    assert resolve_state("MP").name == "Madhya Pradesh"
    assert resolve_state("IN-MP").name == "Madhya Pradesh"
    assert resolve_state("orissa").name == "Odisha"
    assert resolve_state("pondicherry").name == "Puducherry"
    assert resolve_state("IN-TS").name == "Telangana"

    mp_region = resolve_region(state="Madhya Pradesh")
    assert mp_region.region_scope == "state"
    assert mp_region.state == "Madhya Pradesh"
    assert mp_region.city is None

    india_region = resolve_region(all_india=True)
    assert india_region.region_scope == "country"


def test_state_level_nl_parsing() -> None:
    r1 = parse_deterministic_nl_filter("businesses in madhya pradesh")
    assert r1.state == "Madhya Pradesh"
    assert r1.city is None
    assert r1.q is None

    r2 = parse_deterministic_nl_filter("verified businesses in madhya pradesh")
    assert r2.state == "Madhya Pradesh"
    assert r2.verified_only is True
    assert r2.q is None

    r3 = parse_deterministic_nl_filter("clinics in indore")
    assert r3.city == "Indore"
    assert r3.state == "Madhya Pradesh"
    assert r3.category == "clinic"
    assert r3.q is None

    r4 = parse_deterministic_nl_filter("cafes in jammu and kashmir")
    assert r4.state == "Jammu and Kashmir"
    assert r4.category == "cafe"
    assert r4.q is None


def _create_sample_local_parquet(path: Path) -> None:
    escaped = str(path.resolve()).replace("\\", "/").replace("'", "''")
    con = duckdb.connect(database=":memory:")
    try:
        con.execute(
            f"""
            COPY (
                SELECT * FROM (
                    VALUES
                    ('mp-1', 'Indore Coffee House', 'cafe', 'cafe', []::VARCHAR[], []::VARCHAR[],
                     0.92, 'open', 'MG Road, Indore 452001', 'Indore', 'IN-MP', '452001', 'IN',
                     ['+919826011111'], ['https://indorecoffee.in'], []::VARCHAR[], ['hi@indorecoffee.in'],
                     []::STRUCT(dataset VARCHAR)[], 22.7196, 75.8577, '2026-12-16.0'),
                    ('mp-2', 'Bhopal Book Shop', 'bookstore', 'bookstore', []::VARCHAR[], []::VARCHAR[],
                     0.88, 'open', 'MP Nagar, Bhopal 462011', 'Bhopal', 'IN-MP', '462011', 'IN',
                     ['+919826022222'], []::VARCHAR[], []::VARCHAR[], []::VARCHAR[],
                     []::STRUCT(dataset VARCHAR)[], 23.2332, 77.4343, '2026-12-16.0'),
                    ('mp-3', 'Blocked MP Clinic', 'clinic', 'clinic', []::VARCHAR[], []::VARCHAR[],
                     0.95, 'open', 'Vijay Nagar, Indore 452010', 'Indore', 'IN-MP', '452010', 'IN',
                     ['+919826099999'], []::VARCHAR[], []::VARCHAR[], []::VARCHAR[],
                     []::STRUCT(dataset VARCHAR)[], 22.7533, 75.8937, '2026-12-16.0'),
                    ('mh-1', 'Pune Outside Cafe', 'cafe', 'cafe', []::VARCHAR[], []::VARCHAR[],
                     0.90, 'open', 'FC Road, Pune 411004', 'Pune', 'IN-MH', '411004', 'IN',
                     ['+919822011111'], []::VARCHAR[], []::VARCHAR[], []::VARCHAR[],
                     []::STRUCT(dataset VARCHAR)[], 18.5204, 73.8567, '2026-12-16.0')
                ) AS t(
                    id, name, primary_category, basic_category, taxonomy_hierarchy, alternate_categories,
                    confidence, operating_status, address_freeform, addr_locality, addr_region,
                    addr_postcode, addr_country, phones, websites, socials, emails, sources,
                    latitude, longitude, release_version
                )
            ) TO '{escaped}' (FORMAT PARQUET);
            """
        )
    finally:
        con.close()


def test_local_parquet_all_categories_and_on_demand_endpoint(
    client: TestClient, db_session: Session, tmp_path: Path, monkeypatch
) -> None:
    pq_path = tmp_path / "india_overture_places.parquet"
    _create_sample_local_parquet(pq_path)

    # Test local Parquet fast-path with unrestricted 'all' categories
    adapter = OverturePlacesAdapter(local_parquet_path=pq_path)
    mp_region = resolve_region(state="Madhya Pradesh")
    places = adapter.fetch(mp_region, ["all"])
    assert adapter.last_source_mode == "local_parquet"
    # Pune row (IN-MH) MUST be excluded; all 3 MP rows (including unmapped bookstore) included!
    assert {p.source_record_id for p in places} == {"mp-1", "mp-2", "mp-3"}
    assert any(p.canonical_category == "bookstore" for p in places)

    # Test on-demand endpoint with suppression list enforcement
    SuppressionService.add_rule(
        db_session,
        match_type="phone",
        match_value="+919826099999",
        reason="Opt-out",
    )
    db_session.commit()

    monkeypatch.setattr(
        "backend.api.ingest.OverturePlacesAdapter",
        lambda limit=None: OverturePlacesAdapter(local_parquet_path=pq_path, limit=limit),
    )

    resp = client.post(
        "/api/v1/ingest/location",
        json={"state": "Madhya Pradesh", "categories": ["all"], "limit": 50},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["source_mode"] == "local_parquet"
    assert body["added_count"] == 2
    assert body["suppressed_excluded"] == 1
    assert body["total_in_region"] == 2

    # Confirm state filter query returns those exact 2 MP records
    list_resp = client.get("/api/v1/businesses", params={"state": "Madhya Pradesh"})
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 2
    assert {b["business_name"] for b in list_resp.json()["items"]} == {
        "Indore Coffee House",
        "Bhopal Book Shop",
    }

    # Confirm /meta exposes all 36 Indian states & UTs
    meta_resp = client.get("/api/v1/businesses/meta")
    assert meta_resp.status_code == 200
    assert len(meta_resp.json()["all_indian_states"]) == 36
    assert "Madhya Pradesh" in meta_resp.json()["states"]
