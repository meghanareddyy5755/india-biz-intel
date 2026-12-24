import csv
import io

import openpyxl
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.models import Business, ExportLog
from backend.exports.exporter import (
    EXPORT_HEADERS,
    escape_formula_injection,
    sanitize_phone_for_csv,
    sanitize_phone_for_xlsx,
)


def test_escape_formula_injection_unit() -> None:
    assert escape_formula_injection("=SUM(1,2)") == "'=SUM(1,2)"
    assert escape_formula_injection("+1+1") == "'+1+1"
    assert escape_formula_injection("-2+3") == "'-2+3"
    assert escape_formula_injection("@CMD|calc") == "'@CMD|calc"
    assert escape_formula_injection("\t=1+1") == "'\t=1+1"
    assert escape_formula_injection("\r=1+1") == "'\r=1+1"
    assert escape_formula_injection("   =CMD|'/C calc'!A0") == "'   =CMD|'/C calc'!A0"
    assert escape_formula_injection("Normal Cafe Name") == "Normal Cafe Name"
    assert escape_formula_injection(None) == ""
    assert sanitize_phone_for_xlsx("+919848012345") == "+919848012345"
    assert sanitize_phone_for_xlsx("=1+2") == "'=1+2"
    assert sanitize_phone_for_csv("+919848012345") == "'+919848012345"


def test_xlsx_export_formatting_text_phone_and_formula_safety(
    client: TestClient, db_session: Session
) -> None:
    biz = Business(
        business_name="=CMD|'/C calc'!A0",
        normalized_name="cmd calc",
        category="cafe",
        complete_address="+1+2 Malicious Address",
        locality="@SUM(1+1)",
        city="Hyderabad",
        state="Telangana",
        pin_code="500075",
        phone_e164="+919848012345",
        whatsapp_e164="+919848099999",
        website_url="https://safe.example.in",
        website_domain="safe.example.in",
        primary_source="overture_maps",
        source_license="CDLA-Permissive-2.0; ODbL-1.0",
        attribution_text="Overture Maps Foundation; © OpenStreetMap contributors",
        contains_osm_odbl=True,
    )
    db_session.add(biz)
    db_session.commit()

    resp = client.get(
        "/api/v1/exports/xlsx",
        params={"city": "Hyderabad"},
        headers={"X-Requested-By": "pytest-runner"},
    )
    assert resp.status_code == 200
    assert resp.headers["X-Export-Row-Count"] == "1"

    wb = openpyxl.load_workbook(io.BytesIO(resp.content))
    assert "Businesses" in wb.sheetnames
    assert "Attribution & Export Info" in wb.sheetnames

    ws = wb["Businesses"]
    headers = tuple(ws.cell(1, c).value for c in range(1, len(EXPORT_HEADERS) + 1))
    assert headers == EXPORT_HEADERS

    # Frozen header & auto-filter
    assert ws.freeze_panes == "A2"
    assert ws.auto_filter.ref is not None

    # Phone, WhatsApp, and PIN strictly stored as text (@) preserving +91
    phone_cell = ws.cell(2, 3)
    wa_cell = ws.cell(2, 4)
    pin_cell = ws.cell(2, 9)

    assert phone_cell.data_type == "s"
    assert phone_cell.number_format == "@"
    assert phone_cell.value == "+919848012345"

    assert wa_cell.data_type == "s"
    assert wa_cell.number_format == "@"
    assert wa_cell.value == "+919848099999"

    assert pin_cell.data_type == "s"
    assert pin_cell.number_format == "@"
    assert pin_cell.value == "500075"

    # Formula payloads escaped safely as strings
    name_cell = ws.cell(2, 2)
    addr_cell = ws.cell(2, 6)
    loc_cell = ws.cell(2, 7)
    assert name_cell.data_type == "s" and name_cell.value == "'=CMD|'/C calc'!A0"
    assert addr_cell.data_type == "s" and addr_cell.value == "'+1+2 Malicious Address"
    assert loc_cell.data_type == "s" and loc_cell.value == "'@SUM(1+1)"

    # Audit log written
    log = db_session.execute(select(ExportLog)).scalar_one()
    assert log.export_format == "xlsx"
    assert log.requested_by == "pytest-runner"
    assert log.row_count == 1
    assert len(log.file_sha256) == 64
    assert log.file_size_bytes == len(resp.content)


def test_csv_export_formula_safety_and_audit_log(
    client: TestClient, db_session: Session
) -> None:
    biz = Business(
        business_name="-Dangerous Gym",
        normalized_name="dangerous gym",
        category="gym",
        complete_address="=HYPERLINK(\"http://evil\",\"Click\")",
        locality="Kokapet",
        city="Hyderabad",
        state="Telangana",
        pin_code="500075",
        phone_e164="+919848055555",
        whatsapp_e164="+919848066666",
        primary_source="osm",
        source_license="ODbL-1.0",
        attribution_text="© OpenStreetMap contributors",
        contains_osm_odbl=True,
    )
    db_session.add(biz)
    db_session.commit()

    resp = client.get("/api/v1/exports/csv", params={"city": "Hyderabad"})
    assert resp.status_code == 200
    rows = list(csv.reader(io.StringIO(resp.content.decode("utf-8-sig"))))
    assert tuple(rows[0]) == EXPORT_HEADERS
    data_row = rows[1]
    assert data_row[1] == "'-Dangerous Gym"
    assert data_row[2] == "'+919848055555"
    assert data_row[3] == "'+919848066666"
    assert data_row[5].startswith("'=")

    log = db_session.execute(select(ExportLog)).scalar_one()
    assert log.export_format == "csv"
    assert log.row_count == 1
