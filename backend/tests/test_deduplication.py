from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.adapters.base import CanonicalPlace, SourceAdapter
from backend.adapters.locations import RegionConfig, resolve_region
from backend.db.models import Business, RawOsmPlace, RawOverturePlace
from backend.services.ingestion import IngestionPipeline


class _StubAdapter(SourceAdapter):
    def __init__(self, source_name: str, license_name: str, places: list[CanonicalPlace]) -> None:
        self.source_name = source_name
        self.license_name = license_name
        self._places = places

    def fetch(self, region: RegionConfig, categories: list[str]) -> list[CanonicalPlace]:
        return self._places


def test_cross_source_dedup_and_separate_raw_tables(db_session: Session) -> None:
    region = resolve_region("hyderabad")

    overture_places = [
        CanonicalPlace(
            source_name="overture_maps",
            source_record_id="ov-001",
            source_url="https://docs.overturemaps.org/guides/places/",
            license_name="CDLA-Permissive-2.0",
            license_url="https://cdla.dev/permissive-2-0/",
            attribution_text="Overture Maps Foundation",
            is_odbl=False,
            name="Third Wave Coffee",
            canonical_category="cafe",
            raw_category="coffee_shop",
            address_freeform="Kokapet Main Road, Hyderabad 500075",
            locality="Kokapet",
            city="Hyderabad",
            state="Telangana",
            latitude=17.39200,
            longitude=78.33200,
            phones=["098480 12345"],
            websites=[],
            release_version="2026-12-16.0",
        ),
        # Franchise branch ~5km away sharing central helpline — MUST NOT merge
        CanonicalPlace(
            source_name="overture_maps",
            source_record_id="ov-002",
            source_url="https://docs.overturemaps.org/guides/places/",
            license_name="CDLA-Permissive-2.0",
            license_url="https://cdla.dev/permissive-2-0/",
            attribution_text="Overture Maps Foundation",
            is_odbl=False,
            name="Third Wave Coffee - Gachibowli",
            canonical_category="cafe",
            raw_category="coffee_shop",
            address_freeform="Gachibowli, Hyderabad 500032",
            locality="Gachibowli",
            city="Hyderabad",
            state="Telangana",
            latitude=17.44000,
            longitude=78.34890,
            phones=["+91 98480 12345"],
            websites=["https://thirdwavecoffee.in"],
            release_version="2026-12-16.0",
        ),
    ]

    osm_places = [
        # Duplicate of ov-001 (~25m away, slightly different name, adds website + WhatsApp)
        CanonicalPlace(
            source_name="osm",
            source_record_id="node/999001",
            source_url="https://www.openstreetmap.org/node/999001",
            license_name="ODbL-1.0",
            license_url="https://opendatacommons.org/licenses/odbl/1-0/",
            attribution_text="© OpenStreetMap contributors",
            is_odbl=True,
            name="Third Wave Coffee Cafe",
            canonical_category="cafe",
            raw_category="amenity=cafe",
            locality="Kokapet",
            city="Hyderabad",
            state="Telangana",
            latitude=17.39218,
            longitude=78.33210,
            phones=[],
            whatsapp_raw="https://wa.me/919848099999",
            websites=["https://thirdwavecoffee.in"],
            raw_payload={"amenity": "cafe", "name": "Third Wave Coffee Cafe"},
        ),
    ]

    pipeline = IngestionPipeline()
    report = pipeline.run(
        db_session,
        region,
        ["cafe", "gym"],
        [
            _StubAdapter("overture_maps", "CDLA-Permissive-2.0", overture_places),
            _StubAdapter("osm", "ODbL-1.0", osm_places),
        ],
    )

    # Raw tables strictly separated
    assert len(db_session.execute(select(RawOverturePlace)).scalars().all()) == 2
    osm_rows = db_session.execute(select(RawOsmPlace)).scalars().all()
    assert len(osm_rows) == 1
    assert osm_rows[0].license_name == "ODbL-1.0"

    # Exactly 1 duplicate merged; franchise branch stayed distinct!
    assert report.duplicates_merged == 1
    assert report.total_businesses_in_region == 2

    businesses = db_session.execute(select(Business).order_by(Business.id.asc())).scalars().all()
    merged = businesses[0]
    branch = businesses[1]

    # Per-field provenance preserved on merged business
    assert merged.phone_e164 == "+919848012345"
    assert merged.phone_source == "overture_maps"
    assert merged.whatsapp_e164 == "+919848099999"
    assert merged.whatsapp_source == "osm"
    assert merged.website_domain == "thirdwavecoffee.in"
    assert merged.website_source == "osm"
    assert merged.contains_osm_odbl is True
    assert merged.overture_record_id is not None
    assert merged.osm_record_id is not None

    # Distinct franchise branch remains pure Overture
    assert branch.locality == "Gachibowli"
    assert branch.contains_osm_odbl is False
