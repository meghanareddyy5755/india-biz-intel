from pathlib import Path

import duckdb
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.adapters.base import CanonicalPlace, SourceAdapter
from backend.adapters.foursquare import FoursquareOSAdapter
from backend.adapters.locations import (
    RegionConfig,
    map_osm_tags_to_canonical,
    map_overture_term_to_canonical,
    resolve_region,
)
from backend.adapters.overture import OverturePlacesAdapter
from backend.db.models import Business, RawFoursquarePlace
from backend.services.ingestion import IngestionPipeline
from backend.services.normalization import classify_state_from_pin
from backend.services.renormalize import renormalize_localities
from backend.services.suppression import SuppressionService


def test_expanded_cafe_synonyms_and_ap_cities() -> None:
    for term in (
        "cafe",
        "coffee_shop",
        "tea_room",
        "bakery",
        "patisserie",
        "dessert_shop",
        "juice_bar",
        "bistro",
        "bubble_tea",
        "snack_bar",
    ):
        assert map_overture_term_to_canonical(term) == "cafe", f"Expected cafe for {term}"

    for k, v in (
        ("amenity", "cafe"),
        ("shop", "bakery"),
        ("shop", "pastry"),
        ("shop", "confectionery"),
        ("amenity", "ice_cream"),
        ("amenity", "juice_bar"),
    ):
        assert map_osm_tags_to_canonical({k: v})[0] == "cafe"

    ap_cities = (
        "visakhapatnam",
        "vijayawada",
        "guntur",
        "tirupati",
        "nellore",
        "rajahmundry",
        "kakinada",
        "kurnool",
    )
    for city in ap_cities:
        reg = resolve_region(city)
        assert reg.state == "Andhra Pradesh"
        assert reg.city is not None

    assert resolve_region("rajamahendravaram").city == "Rajahmundry"


def test_overture_limit_orders_by_confidence_without_website_bias(tmp_path: Path) -> None:
    pq = tmp_path / "ap_bias_test.parquet"
    escaped = str(pq.resolve()).replace("\\", "/").replace("'", "''")
    con = duckdb.connect(database=":memory:")
    try:
        con.execute(
            f"""
            COPY (
                SELECT * FROM (
                    VALUES
                    ('small-no-web', 'Vizag Chai Point', 'tea_room', 'cafe', []::VARCHAR[], []::VARCHAR[],
                     0.96, 'open', 'MVP Colony, Visakhapatnam 530017', 'Visakhapatnam', 'IN-AP', '530017', 'IN',
                     []::VARCHAR[], []::VARCHAR[], []::VARCHAR[], []::VARCHAR[],
                     []::STRUCT(dataset VARCHAR)[], 17.735, 83.332, '2026-12-16.0'),
                    ('chain-with-web', 'Lower Conf Web Cafe', 'cafe', 'cafe', []::VARCHAR[], []::VARCHAR[],
                     0.62, 'open', 'Beach Rd, Visakhapatnam 530003', 'Visakhapatnam', 'IN-AP', '530003', 'IN',
                     ['+918912345678'], ['https://example.in'], []::VARCHAR[], []::VARCHAR[],
                     []::STRUCT(dataset VARCHAR)[], 17.710, 83.310, '2026-12-16.0')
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

    adapter = OverturePlacesAdapter(local_parquet_path=pq, limit=1)
    places = adapter.fetch(resolve_region(state="Andhra Pradesh"), ["cafe"])
    assert len(places) == 1
    assert places[0].source_record_id == "small-no-web"
    assert places[0].websites == []


def test_foursquare_adapter_skips_without_token_and_ingests_with_apache_license(
    db_session: Session, tmp_path: Path
) -> None:
    ap_region = resolve_region("vijayawada")

    # Without HF_TOKEN -> returns [] gracefully
    blank_adapter = FoursquareOSAdapter(hf_token="")
    assert blank_adapter.fetch(ap_region, ["cafe"]) == []

    # Local Foursquare-schema Parquet test
    pq = tmp_path / "fsq_sample.parquet"
    escaped = str(pq.resolve()).replace("\\", "/").replace("'", "''")
    con = duckdb.connect(database=":memory:")
    try:
        con.execute(
            f"""
            COPY (
                SELECT * FROM (
                    VALUES
                    ('fsq-001', 'Benz Circle Bakery', 16.497, 80.654,
                     'Benz Circle, Vijayawada', 'Vijayawada', 'AP', '520010', 'IN',
                     '0866-2471234', NULL, 'hi@benzbakery.in',
                     ['Dining and Drinking > Bakery'], '2026-12-01', NULL),
                    ('fsq-closed', 'Closed Cafe', 16.500, 80.650,
                     'MG Road', 'Vijayawada', 'AP', '520010', 'IN',
                     NULL, NULL, NULL,
                     ['Dining and Drinking > Cafe'], '2025-01-01', '2026-01-01'),
                    ('fsq-blocked', 'Suppressed Bakery', 16.502, 80.651,
                     'MG Road', 'Vijayawada', 'AP', '520010', 'IN',
                     '9848000111', NULL, NULL,
                     ['Dining and Drinking > Bakery'], '2026-12-01', NULL)
                ) AS t(
                    fsq_place_id, name, latitude, longitude, address, locality, region,
                    postcode, country, tel, website, email, fsq_category_labels,
                    date_refreshed, date_closed
                )
            ) TO '{escaped}' (FORMAT PARQUET);
            """
        )
    finally:
        con.close()

    SuppressionService.add_rule(
        db_session,
        match_type="phone",
        match_value="+919848000111",
        reason="Opt-out",
    )
    db_session.commit()

    adapter = FoursquareOSAdapter(local_parquet_path=pq)
    report = IngestionPipeline().run(db_session, ap_region, ["cafe"], [adapter])

    # Closed row filtered out in SQL; suppressed row blocked at pipeline
    assert report.raw_foursquare_ingested == 2
    assert report.suppressed_excluded == 1
    assert report.added_count == 1

    raw_rows = db_session.execute(select(RawFoursquarePlace)).scalars().all()
    assert len(raw_rows) == 2
    assert all(r.license_name == "Apache-2.0" for r in raw_rows)

    biz = db_session.execute(select(Business)).scalar_one()
    assert biz.business_name == "Benz Circle Bakery"
    assert biz.primary_source == "foursquare_os"
    assert biz.source_license == "Apache-2.0"
    assert biz.foursquare_record_id is not None
    assert biz.website_url is None


def test_india_post_pin_prefix_classifier_and_retagging(db_session: Session) -> None:
    expected = {
        "500075": "Telangana",
        "506001": "Telangana",
        "515001": "Andhra Pradesh",
        "520010": "Andhra Pradesh",
        "530003": "Andhra Pradesh",
        "560001": "Karnataka",
        "600020": "Tamil Nadu",
        "605001": "Puducherry",
        "452001": "Madhya Pradesh",
        "400001": "Maharashtra",
        "403001": "Goa",
        "110001": "Delhi",
        "160017": "Chandigarh",
        "248001": "Uttarakhand",
        "737101": "Sikkim",
        "744101": "Andaman and Nicobar Islands",
        "834001": "Jharkhand",
        "900001": None,  # APS
    }
    for pin, expected_state in expected.items():
        assert classify_state_from_pin(pin) == expected_state, f"Failed for PIN {pin}"

    # Ingestion auto-corrects state from PIN prefix
    class _Stub(SourceAdapter):
        source_name = "overture_maps"
        license_name = "CDLA-Permissive-2.0"

        def fetch(self, region: RegionConfig, categories: list[str]) -> list[CanonicalPlace]:
            return [
                CanonicalPlace(
                    source_name="overture_maps",
                    source_record_id="ov-hyd-in-ap-bbox",
                    license_name="CDLA-Permissive-2.0",
                    license_url="https://cdla.dev/permissive-2-0/",
                    attribution_text="Overture Maps Foundation",
                    name="Jubilee Hills Chai",
                    canonical_category="cafe",
                    city="Andhra Pradesh",
                    state="Andhra Pradesh",
                    postcode="500033",
                )
            ]

    IngestionPipeline().run(
        db_session, resolve_region(state="Andhra Pradesh"), ["cafe"], [_Stub()]
    )
    ingested = db_session.execute(
        select(Business).where(Business.business_name == "Jubilee Hills Chai")
    ).scalar_one()
    assert ingested.state == "Telangana"
    assert ingested.city == "Hyderabad"
    assert ingested.locality == "Jubilee Hills"

    # Re-normalization cleanly re-tags pre-existing mis-tagged overlap row
    db_session.add_all(
        [
            Business(
                business_name="Legacy Overlap Cafe",
                normalized_name="legacy overlap cafe",
                category="cafe",
                city="Andhra Pradesh",
                state="Andhra Pradesh",
                pin_code="500081",
                primary_source="overture_maps",
                source_license="CDLA-Permissive-2.0",
                attribution_text="Overture Maps Foundation",
            ),
            Business(
                business_name="Real Vizag Cafe",
                normalized_name="real vizag cafe",
                category="cafe",
                city="Visakhapatnam",
                state="Andhra Pradesh",
                pin_code="530003",
                primary_source="overture_maps",
                source_license="CDLA-Permissive-2.0",
                attribution_text="Overture Maps Foundation",
            ),
        ]
    )
    db_session.commit()

    report = renormalize_localities(db_session, city=None)
    assert report.states_retagged == 1
    assert report.retag_transitions == {"Andhra Pradesh -> Telangana": 1}

    overlap = db_session.execute(
        select(Business).where(Business.business_name == "Legacy Overlap Cafe")
    ).scalar_one()
    assert overlap.state == "Telangana"
    assert overlap.city == "Hyderabad"
    assert overlap.locality == "Madhapur"

    vizag = db_session.execute(
        select(Business).where(Business.business_name == "Real Vizag Cafe")
    ).scalar_one()
    assert vizag.state == "Andhra Pradesh"
