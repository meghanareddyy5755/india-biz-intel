import json

import httpx
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.db.models import Business
from backend.services.nl_filter import parse_deterministic_nl_filter, translate_nl_query
from backend.services.normalization import AGGREGATOR_DOMAINS


def test_required_aggregator_domains_present() -> None:
    for domain in ("zoma.to", "magicpin.in", "eazydiner.com", "dineout.co.in"):
        assert domain in AGGREGATOR_DOMAINS


def test_deterministic_nl_filter_parsing() -> None:
    res1 = parse_deterministic_nl_filter(
        "Cafes in Kokapet without a website that have a listed phone"
    )
    assert res1.category == "cafe"
    assert res1.locality == "Kokapet"
    assert res1.city == "Hyderabad"
    assert res1.website == "none"
    assert res1.phone == "found"
    assert res1.whatsapp == "all"

    res2 = parse_deterministic_nl_filter(
        "Gyms in Jubilee Hills with WhatsApp and verified contact"
    )
    assert res2.category == "gym"
    assert res2.locality == "Jubilee Hills"
    assert res2.whatsapp == "found"
    assert res2.verified_only is True

    res3 = parse_deterministic_nl_filter("Cafes in 500075")
    assert res3.pin_code == "500075"
    assert res3.city == "Hyderabad"

    res4 = parse_deterministic_nl_filter("Gyms in Chennai without phone")
    assert res4.city == "Chennai"
    assert res4.state == "Tamil Nadu"
    assert res4.phone == "none"


def test_gemini_mock_success_and_error_fallback() -> None:
    def ok_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "category": "cafe",
                                            "city": "Hyderabad",
                                            "state": "Telangana",
                                            "locality": "Kokapet",
                                            "website": "none",
                                            "phone": "found",
                                            "whatsapp": "all",
                                            "verified_only": False,
                                            "exclude_odbl": False,
                                        }
                                    )
                                }
                            ]
                        }
                    }
                ]
            },
        )

    with httpx.Client(transport=httpx.MockTransport(ok_handler)) as mock_client:
        out = translate_nl_query(
            "Cafes in Kokapet without a website that have a listed phone",
            api_key="test-key",
            http_client=mock_client,
        )
    assert out.engine == "gemini"
    assert out.filters.category == "cafe"
    assert out.filters.locality == "Kokapet"
    assert out.filters.website == "none"
    assert out.filters.phone == "found"
    assert len(out.applied_chips) >= 4

    def fail_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="error")

    with httpx.Client(transport=httpx.MockTransport(fail_handler)) as mock_client:
        fallback = translate_nl_query(
            "Cafes in Kokapet without a website that have a listed phone",
            api_key="test-key",
            http_client=mock_client,
        )
    assert fallback.engine == "deterministic_fallback"
    assert fallback.warning is not None
    assert fallback.filters.locality == "Kokapet"
    assert fallback.filters.website == "none"


def test_nl_filter_endpoint_and_meta_and_cors(
    client: TestClient, db_session: Session
) -> None:
    db_session.add_all(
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
                website_url=None,
                primary_source="overture_maps",
                source_license="CDLA-Permissive-2.0",
                attribution_text="Overture Maps Foundation",
                is_contact_verified=True,
            ),
            Business(
                business_name="Web Cafe Kokapet",
                normalized_name="web cafe kokapet",
                category="cafe",
                locality="Kokapet",
                city="Hyderabad",
                state="Telangana",
                pin_code="500075",
                phone_e164="+919948900020",
                website_url="https://webcafe.example.in",
                primary_source="overture_maps",
                source_license="CDLA-Permissive-2.0",
                attribution_text="Overture Maps Foundation",
            ),
        ]
    )
    db_session.commit()

    nl_resp = client.post(
        "/api/v1/search/nl-filter",
        json={"query": "Cafes in Kokapet without a website that have a listed phone"},
        headers={"Origin": "http://localhost:3000"},
    )
    assert nl_resp.status_code == 200
    assert nl_resp.headers.get("access-control-allow-origin") == "http://localhost:3000"
    filters = nl_resp.json()["filters"]

    # Execute returned filters directly against DB endpoint
    query_params = {k: v for k, v in filters.items() if v is not None and v != "all" and v is not False}
    list_resp = client.get("/api/v1/businesses", params=query_params)
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1
    assert list_resp.json()["items"][0]["business_name"] == "Bean Board Kokapet"

    # Confirm /meta endpoint works
    meta_resp = client.get("/api/v1/businesses/meta")
    assert meta_resp.status_code == 200
    meta = meta_resp.json()
    assert meta["total_businesses"] == 2
    assert meta["with_phone"] == 2
    assert meta["with_website"] == 1
    assert meta["verified_count"] == 1
    assert "Hyderabad" in meta["cities"]


def test_gemini_http_error_logs_diagnostics_without_key(caplog) -> None:
    secret_key = "AIzaSy-SUPER-SECRET-TEST-KEY-98765"
    seen_headers: dict[str, str] = {}
    seen_url: list[str] = []

    def error_handler(request: httpx.Request) -> httpx.Response:
        seen_headers.update(dict(request.headers))
        seen_url.append(str(request.url))
        return httpx.Response(
            404,
            text='{"error":{"code":404,"message":"models/gemini-bad is not found"}}',
        )

    with caplog.at_level("WARNING", logger="backend.services.nl_filter"):
        with httpx.Client(transport=httpx.MockTransport(error_handler)) as mock_client:
            resp = translate_nl_query(
                "Cafes in Kokapet",
                api_key=secret_key,
                model="gemini-bad",
                http_client=mock_client,
            )

    assert resp.engine == "deterministic_fallback"
    assert resp.warning == "Gemini unavailable (HTTP 404); used deterministic fallback."
    # Key passed via header only, never in URL query string
    assert seen_headers.get("x-goog-api-key") == secret_key
    assert secret_key not in seen_url[0]
    assert "key=" not in seen_url[0]
    # Logs contain exact HTTP status and body snippet, never the secret key
    combined_logs = " ".join(r.getMessage() for r in caplog.records)
    assert "HTTP 404" in combined_logs
    assert "models/gemini-bad is not found" in combined_logs
    assert secret_key not in combined_logs
