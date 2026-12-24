from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.adapters.base import CanonicalPlace, SourceAdapter
from backend.adapters.locations import RegionConfig, resolve_region
from backend.db.models import Business, ExportLog, RemovalRequest, SuppressionEntry
from backend.services.ingestion import IngestionPipeline
from backend.services.suppression import SuppressionService


class _StubAdapter(SourceAdapter):
    source_name = "overture_maps"
    license_name = "CDLA-Permissive-2.0"

    def __init__(self, places: list[CanonicalPlace]) -> None:
        self._places = places

    def fetch(self, region: RegionConfig, categories: list[str]) -> list[CanonicalPlace]:
        return self._places


def _make_place(ov_id: str, name: str, phone: str, website: str) -> CanonicalPlace:
    return CanonicalPlace(
        source_name="overture_maps",
        source_record_id=ov_id,
        source_url="https://docs.overturemaps.org/guides/places/",
        license_name="CDLA-Permissive-2.0",
        license_url="https://cdla.dev/permissive-2-0/",
        attribution_text="Overture Maps Foundation",
        is_odbl=False,
        name=name,
        canonical_category="cafe",
        raw_category="cafe",
        city="Hyderabad",
        state="Telangana",
        locality="Kokapet",
        latitude=17.392,
        longitude=78.332,
        phones=[phone],
        websites=[website],
        release_version="2026-12-16.0",
    )


def test_suppression_blocks_during_ingestion(db_session: Session) -> None:
    SuppressionService.add_rule(
        db_session,
        match_type="phone",
        match_value="+91 90000 11111",
        reason="Owner opt-out prior to ingest",
    )
    SuppressionService.add_rule(
        db_session,
        match_type="website_domain",
        match_value="https://www.blockedcafe.in/",
        reason="Domain opt-out",
    )
    SuppressionService.add_rule(
        db_session,
        match_type="source_id",
        match_value="overture_maps:ov-blocked-src",
        reason="Source ID opt-out",
    )
    db_session.commit()

    places = [
        _make_place("ov-p1", "Phone Blocked Cafe", "9000011111", "https://ok1.in"),
        _make_place("ov-p2", "Domain Blocked Cafe", "9000022222", "https://blockedcafe.in"),
        _make_place("ov-blocked-src", "Source Blocked Cafe", "9000033333", "https://ok3.in"),
        _make_place("ov-ok", "Allowed Cafe", "9000044444", "https://allowed.in"),
    ]

    report = IngestionPipeline().run(
        db_session, resolve_region("hyderabad"), ["cafe"], [_StubAdapter(places)]
    )
    assert report.suppressed_excluded == 3
    assert report.total_businesses_in_region == 1
    biz = db_session.execute(select(Business)).scalar_one()
    assert biz.business_name == "Allowed Cafe"


def test_removal_request_suppresses_from_search_and_export(
    client: TestClient, db_session: Session
) -> None:
    biz_remove = Business(
        business_name="Opt Out Cafe",
        normalized_name="opt out cafe",
        category="cafe",
        locality="Kokapet",
        city="Hyderabad",
        state="Telangana",
        phone_e164="+919999988888",
        website_url="https://optoutcafe.in",
        website_domain="optoutcafe.in",
        primary_source="overture_maps",
        source_license="CDLA-Permissive-2.0",
        attribution_text="Overture Maps Foundation",
    )
    biz_keep = Business(
        business_name="Visible Cafe",
        normalized_name="visible cafe",
        category="cafe",
        locality="Kokapet",
        city="Hyderabad",
        state="Telangana",
        phone_e164="+919999977777",
        primary_source="overture_maps",
        source_license="CDLA-Permissive-2.0",
        attribution_text="Overture Maps Foundation",
    )
    db_session.add_all([biz_remove, biz_keep])
    db_session.commit()

    resp = client.post(
        "/api/v1/compliance/removal-requests",
        json={
            "business_id": biz_remove.id,
            "requester_name": "Manager",
            "requester_email": "manager@optoutcafe.in",
            "reason": "Please remove our listing",
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["status"] == "verified_suppressed"
    assert data["suppressed_businesses_count"] == 1

    # Persisted in removal_requests and suppression_list
    assert len(db_session.execute(select(RemovalRequest)).scalars().all()) == 1
    assert len(db_session.execute(select(SuppressionEntry)).scalars().all()) >= 2

    # Hidden from search & detail
    search_resp = client.get("/api/v1/businesses", params={"city": "Hyderabad"})
    assert search_resp.json()["total"] == 1
    assert search_resp.json()["items"][0]["business_name"] == "Visible Cafe"
    assert client.get(f"/api/v1/businesses/{biz_remove.id}").status_code == 404

    # Excluded from export & recorded in export_logs
    exp_resp = client.get("/api/v1/exports/csv", params={"city": "Hyderabad"})
    assert exp_resp.status_code == 200
    csv_text = exp_resp.content.decode("utf-8-sig")
    assert "Visible Cafe" in csv_text
    assert "Opt Out Cafe" not in csv_text

    log = db_session.execute(select(ExportLog)).scalar_one()
    assert log.row_count == 1
    assert log.suppressed_excluded_count >= 1
