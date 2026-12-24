import json
import time

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.adapters.locations import map_osm_tags_to_canonical, map_overture_term_to_canonical
from backend.auth.clerk import ClerkJWTVerifier
from backend.config import get_settings
from backend.db.models import Business, CreditLedgerEntry, Workspace
from backend.services.nl_filter import parse_deterministic_nl_filter


def test_expanded_categories_mapping_and_nl_filter() -> None:
    assert map_overture_term_to_canonical("restaurant") == "restaurant"
    assert map_overture_term_to_canonical("biryani_restaurant") == "restaurant"
    assert map_overture_term_to_canonical("dental_clinic") == "clinic"
    assert map_overture_term_to_canonical("beauty_salon") == "salon"
    assert map_overture_term_to_canonical("boutique_hotel") == "hotel"

    assert map_osm_tags_to_canonical({"amenity": "restaurant"})[0] == "restaurant"
    assert map_osm_tags_to_canonical({"amenity": "clinic"})[0] == "clinic"
    assert map_osm_tags_to_canonical({"healthcare": "dentist"})[0] == "clinic"
    assert map_osm_tags_to_canonical({"shop": "hairdresser"})[0] == "salon"
    assert map_osm_tags_to_canonical({"tourism": "hotel"})[0] == "hotel"

    assert parse_deterministic_nl_filter("Clinics in Warangal with phone").category == "clinic"
    assert parse_deterministic_nl_filter("Restaurants in Chennai").category == "restaurant"
    assert parse_deterministic_nl_filter("Salons in Madhapur").category == "salon"
    assert parse_deterministic_nl_filter("Hotels in Hyderabad").category == "hotel"


def _seed_multicity(session: Session) -> None:
    session.add_all(
        [
            Business(
                business_name="Bean Board Kokapet",
                normalized_name="bean board kokapet",
                category="cafe",
                locality="Kokapet",
                city="Hyderabad",
                state="Telangana",
                pin_code="500075",
                phone_e164="+919948900010",
                primary_source="overture_maps",
                source_license="CDLA-Permissive-2.0",
                attribution_text="Overture Maps Foundation",
            ),
            Business(
                business_name="Marina Fitness Chennai",
                normalized_name="marina fitness chennai",
                category="gym",
                locality="Adyar",
                city="Chennai",
                state="Tamil Nadu",
                pin_code="600020",
                phone_e164="+919840012345",
                primary_source="overture_maps",
                source_license="CDLA-Permissive-2.0",
                attribution_text="Overture Maps Foundation",
            ),
            Business(
                business_name="Kakatiya Dental Clinic",
                normalized_name="kakatiya dental clinic",
                category="clinic",
                locality="Hanamkonda",
                city="Warangal",
                state="Telangana",
                pin_code="506001",
                phone_e164="+919849012345",
                primary_source="osm",
                source_license="ODbL-1.0",
                attribution_text="© OpenStreetMap contributors",
                contains_osm_odbl=True,
            ),
        ]
    )
    session.commit()


def test_multicity_filters_credit_deduction_and_workspace_isolation(
    client: TestClient, db_session: Session
) -> None:
    _seed_multicity(db_session)

    # Multi-city filters
    assert client.get("/api/v1/businesses", params={"city": "Chennai", "category": "gym"}).json()["total"] == 1
    assert client.get("/api/v1/businesses", params={"city": "Warangal", "category": "clinic"}).json()["total"] == 1
    assert client.get("/api/v1/businesses", params={"locality": "Kokapet"}).json()["total"] == 1

    # Workspace A starts with 100 free monthly credits
    ws_a_resp = client.get("/api/v1/workspaces/me", headers={"X-Workspace-Slug": "alpha"})
    assert ws_a_resp.status_code == 200
    assert ws_a_resp.json()["credits_remaining"] == 100
    assert ws_a_resp.json()["monthly_credit_allowance"] == 100

    # Export XLSX from Workspace A deducts 1 credit (100 -> 99)
    exp_a = client.get(
        "/api/v1/exports/xlsx",
        params={"city": "Chennai", "category": "gym"},
        headers={"X-Workspace-Slug": "alpha"},
    )
    assert exp_a.status_code == 200
    assert exp_a.headers["X-Credits-Deducted"] == "1"
    assert exp_a.headers["X-Credits-Remaining"] == "99"

    # Export CSV from Workspace A deducts 1 credit (99 -> 98)
    exp_a_csv = client.get(
        "/api/v1/exports/csv",
        params={"city": "Warangal", "category": "clinic"},
        headers={"X-Workspace-Slug": "alpha"},
    )
    assert exp_a_csv.status_code == 200
    assert exp_a_csv.headers["X-Credits-Deducted"] == "1"
    assert exp_a_csv.headers["X-Credits-Remaining"] == "98"

    # Workspace B is completely isolated: still 100 credits & 0 export logs
    ws_b_resp = client.get("/api/v1/workspaces/me", headers={"X-Workspace-Slug": "beta"})
    assert ws_b_resp.json()["credits_remaining"] == 100

    logs_a = client.get("/api/v1/exports/logs", headers={"X-Workspace-Slug": "alpha"}).json()
    logs_b = client.get("/api/v1/exports/logs", headers={"X-Workspace-Slug": "beta"}).json()
    assert len(logs_a) == 2
    assert len(logs_b) == 0

    # Drain Workspace B credits to 0 and verify HTTP 402
    ws_b = db_session.execute(select(Workspace).where(Workspace.slug == "beta")).scalar_one()
    db_session.add(
        CreditLedgerEntry(
            workspace_id=ws_b.id,
            delta=-100,
            balance_after=0,
            entry_type="manual_adjustment",
            description="Test exhaustion",
        )
    )
    db_session.commit()

    blocked = client.get(
        "/api/v1/exports/xlsx",
        params={"city": "Chennai"},
        headers={"X-Workspace-Slug": "beta"},
    )
    assert blocked.status_code == 402
    assert blocked.json()["detail"]["error"] == "insufficient_credits"


def test_clerk_jwt_verification_and_mode_enforcement(
    client: TestClient, db_session: Session, monkeypatch
) -> None:
    _seed_multicity(db_session)

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key()))
    public_jwk["kid"] = "test-kid-1"
    public_jwk["use"] = "sig"
    public_jwk["alg"] = "RS256"

    verifier = ClerkJWTVerifier(
        issuer="https://clerk.example.test",
        jwks_data={"keys": [public_jwk]},
    )

    # Enable AUTH_MODE=clerk dynamically
    monkeypatch.setattr(get_settings(), "auth_mode", "clerk")
    monkeypatch.setattr("backend.auth.clerk.get_clerk_verifier", lambda: verifier)

    # Missing Authorization header -> 401
    assert client.get("/api/v1/workspaces/me").status_code == 401

    # Invalid token -> 401
    assert (
        client.get(
            "/api/v1/workspaces/me",
            headers={"Authorization": "Bearer not-a-real-jwt"},
        ).status_code
        == 401
    )

    # Expired token -> 401
    expired_token = jwt.encode(
        {
            "sub": "user_expired",
            "iss": "https://clerk.example.test",
            "exp": int(time.time()) - 60,
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "test-kid-1"},
    )
    assert (
        client.get(
            "/api/v1/workspaces/me",
            headers={"Authorization": f"Bearer {expired_token}"},
        ).status_code
        == 401
    )

    # Valid RS256 org token -> 200 and provisions org workspace
    valid_token = jwt.encode(
        {
            "sub": "user_12345",
            "email": "founder@indiabiz.test",
            "org_id": "org_hyderabad_team",
            "org_slug": "hyderabad-team",
            "org_role": "org:admin",
            "iss": "https://clerk.example.test",
            "exp": int(time.time()) + 3600,
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "test-kid-1"},
    )
    ok_resp = client.get(
        "/api/v1/workspaces/me",
        headers={"Authorization": f"Bearer {valid_token}"},
    )
    assert ok_resp.status_code == 200
    body = ok_resp.json()
    assert body["auth_mode"] == "clerk"
    assert body["user_id"] == "user_12345"
    assert body["workspace_id"] if "workspace_id" in body else body["id"]
    assert body["slug"] == "hyderabad-team"
    assert body["credits_remaining"] == 100
