from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.db.models import Business


def _seed_sample_directory(session: Session) -> None:
    now = datetime.now(timezone.utc)
    rows = [
        Business(
            business_name="Roastery Coffee Kokapet",
            normalized_name="roastery coffee kokapet",
            category="cafe",
            sub_category="coffee_shop",
            complete_address="Plot 12, Kokapet Main Road, Hyderabad 500075",
            locality="Kokapet",
            city="Hyderabad",
            state="Telangana",
            pin_code="500075",
            latitude=17.3920,
            longitude=78.3320,
            phone_e164="+919848011111",
            phone_source="overture_maps",
            phone_last_checked_at=now,
            whatsapp_e164="+919848011111",
            whatsapp_source="osm",
            whatsapp_last_checked_at=now,
            website_url=None,
            website_domain=None,
            primary_source="overture_maps",
            source_license="CDLA-Permissive-2.0; ODbL-1.0",
            attribution_text="Overture Maps Foundation; © OpenStreetMap contributors",
            contains_osm_odbl=True,
            is_contact_verified=True,
            last_verified_at=now - timedelta(days=1),
            licensed_rating=4.6,
            licensed_review_count=120,
            licensed_rating_source="licensed_partner",
        ),
        Business(
            business_name="Brew Haven Kokapet",
            normalized_name="brew haven kokapet",
            category="cafe",
            sub_category="cafe",
            complete_address="Financial District Link Rd, Kokapet, Hyderabad 500075",
            locality="Kokapet",
            city="Hyderabad",
            state="Telangana",
            pin_code="500075",
            latitude=17.3950,
            longitude=78.3350,
            phone_e164="+919848022222",
            phone_source="overture_maps",
            website_url="https://brewhaven.example.in",
            website_domain="brewhaven.example.in",
            website_source="overture_maps",
            primary_source="overture_maps",
            source_license="CDLA-Permissive-2.0",
            attribution_text="Overture Maps Foundation",
            contains_osm_odbl=False,
            is_contact_verified=False,
            last_verified_at=now - timedelta(days=5),
            licensed_rating=4.1,
            licensed_review_count=45,
            licensed_rating_source="licensed_partner",
        ),
        Business(
            business_name="Iron Core Gym",
            normalized_name="iron core gym",
            category="gym",
            sub_category="fitness_center",
            complete_address="Road No 36, Jubilee Hills, Hyderabad 500033",
            locality="Jubilee Hills",
            city="Hyderabad",
            state="Telangana",
            pin_code="500033",
            latitude=17.4310,
            longitude=78.4070,
            phone_e164=None,
            whatsapp_e164=None,
            website_url="https://ironcore.example.in",
            website_domain="ironcore.example.in",
            primary_source="osm",
            source_license="ODbL-1.0",
            attribution_text="© OpenStreetMap contributors",
            contains_osm_odbl=True,
            is_contact_verified=False,
            last_verified_at=None,
            licensed_rating=None,
            licensed_review_count=None,
        ),
        Business(
            business_name="Marina Bean Cafe",
            normalized_name="marina bean cafe",
            category="cafe",
            sub_category="cafe",
            complete_address="Besant Nagar Beach Rd, Chennai 600090",
            locality="Besant Nagar",
            city="Chennai",
            state="Tamil Nadu",
            pin_code="600090",
            latitude=13.0001,
            longitude=80.2668,
            phone_e164="+919840033333",
            phone_source="overture_maps",
            website_url=None,
            primary_source="overture_maps",
            source_license="CDLA-Permissive-2.0",
            attribution_text="Overture Maps Foundation",
            contains_osm_odbl=False,
            is_contact_verified=True,
            last_verified_at=now,
            licensed_rating=4.9,
            licensed_review_count=300,
            licensed_rating_source="licensed_partner",
        ),
    ]
    session.add_all(rows)
    session.commit()


def test_combined_nl_equivalent_filter(client: TestClient, db_session: Session) -> None:
    """'Cafés in Kokapet without a website that have a listed phone'."""
    _seed_sample_directory(db_session)

    resp = client.get(
        "/api/v1/businesses",
        params={
            "city": "Hyderabad",
            "locality": "Kokapet",
            "category": "cafe",
            "website": "none",
            "phone": "found",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 1
    assert body["items"][0]["business_name"] == "Roastery Coffee Kokapet"


def test_contact_verified_and_odbl_filters(client: TestClient, db_session: Session) -> None:
    _seed_sample_directory(db_session)

    assert client.get("/api/v1/businesses", params={"whatsapp": "found"}).json()["total"] == 1
    assert client.get("/api/v1/businesses", params={"whatsapp": "none"}).json()["total"] == 3
    assert client.get("/api/v1/businesses", params={"verified_only": True}).json()["total"] == 2
    assert client.get("/api/v1/businesses", params={"exclude_odbl": True}).json()["total"] == 2
    assert client.get("/api/v1/businesses", params={"pin_code": "500033"}).json()["total"] == 1
    assert client.get("/api/v1/businesses", params={"state": "Tamil Nadu"}).json()["total"] == 1
    assert client.get("/api/v1/businesses", params={"q": "iron"}).json()["total"] == 1


def test_radius_geo_filter(client: TestClient, db_session: Session) -> None:
    _seed_sample_directory(db_session)

    # 2km around Kokapet center catches both Kokapet cafes, excludes Jubilee Hills & Chennai
    resp = client.get(
        "/api/v1/businesses",
        params={"lat": 17.3935, "lon": 78.3335, "radius_km": 2.0},
    )
    assert resp.status_code == 200
    names = {item["business_name"] for item in resp.json()["items"]}
    assert names == {"Roastery Coffee Kokapet", "Brew Haven Kokapet"}

    # Missing companion geo param returns 422
    bad = client.get("/api/v1/businesses", params={"lat": 17.39, "lon": 78.33})
    assert bad.status_code == 422


def test_all_sort_fields(client: TestClient, db_session: Session) -> None:
    _seed_sample_directory(db_session)

    # business_name asc/desc
    asc_names = [i["business_name"] for i in client.get("/api/v1/businesses", params={"sort_by": "business_name", "sort_order": "asc"}).json()["items"]]
    assert asc_names == sorted(asc_names, key=str.lower)

    desc_names = [i["business_name"] for i in client.get("/api/v1/businesses", params={"sort_by": "business_name", "sort_order": "desc"}).json()["items"]]
    assert desc_names == sorted(desc_names, key=str.lower, reverse=True)

    # website_availability desc puts businesses with websites first
    web_desc = client.get("/api/v1/businesses", params={"sort_by": "website_availability", "sort_order": "desc"}).json()["items"]
    assert web_desc[0]["website_url"] is not None
    assert web_desc[-1]["website_url"] is None

    # last_verified_date desc keeps NULLs last
    ver_desc = client.get("/api/v1/businesses", params={"sort_by": "last_verified_date", "sort_order": "desc"}).json()["items"]
    assert ver_desc[0]["business_name"] == "Marina Bean Cafe"
    assert ver_desc[-1]["last_verified_at"] is None

    # rating desc & reviews desc
    rat_desc = client.get("/api/v1/businesses", params={"sort_by": "rating", "sort_order": "desc"}).json()["items"]
    assert rat_desc[0]["licensed_rating"] == 4.9
    assert rat_desc[-1]["licensed_rating"] is None

    rev_desc = client.get("/api/v1/businesses", params={"sort_by": "reviews", "sort_order": "desc"}).json()["items"]
    assert rev_desc[0]["licensed_review_count"] == 300
    assert rev_desc[-1]["licensed_review_count"] is None

    # location & category return valid 200 responses
    assert client.get("/api/v1/businesses", params={"sort_by": "location", "sort_order": "asc"}).status_code == 200
    assert client.get("/api/v1/businesses", params={"sort_by": "category", "sort_order": "asc"}).status_code == 200


def test_sub_locality_matches_address_and_name(client: TestClient, db_session: Session) -> None:
    """Micro-localities inside PIN 500075 match even when PIN fallback labeled locality='Kokapet'."""
    db_session.add(
        Business(
            business_name="Gandipet Lake Cafe",
            normalized_name="gandipet lake cafe",
            category="cafe",
            complete_address="Aziznagar Main Rd, Gandipet, Hyderabad 500075",
            locality="Kokapet",
            city="Hyderabad",
            state="Telangana",
            pin_code="500075",
            primary_source="overture_maps",
            source_license="CDLA-Permissive-2.0",
            attribution_text="Overture Maps Foundation",
        )
    )
    db_session.commit()

    # Matches micro-locality inside complete_address
    r_aziz = client.get("/api/v1/businesses", params={"locality": "aziznagar"})
    assert r_aziz.status_code == 200
    assert r_aziz.json()["total"] == 1
    assert r_aziz.json()["items"][0]["business_name"] == "Gandipet Lake Cafe"

    # Matches micro-locality inside complete_address / business_name (mixed case)
    r_gand = client.get("/api/v1/businesses", params={"locality": "Gandipet"})
    assert r_gand.status_code == 200
    assert r_gand.json()["total"] == 1
