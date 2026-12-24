import csv
import hashlib
import io
import re
from datetime import datetime, timezone
from typing import Literal

import xlsxwriter
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.db.models import Business, ExportLog
from backend.models.schemas import BusinessFilterParams
from backend.services.credits import (
    InsufficientCreditsError,
    calculate_export_credits,
    deduct_export_credits,
    get_credit_balance,
)
from backend.services.search import query_businesses

EXPORT_HEADERS: tuple[str, ...] = (
    "Serial Number",
    "Business Name",
    "Business Phone/Mobile",
    "WhatsApp Number",
    "Website URL",
    "Complete Address",
    "Locality",
    "City & State",
    "PIN Code",
    "Category",
    "Source & Last Checked Date",
)

_FORMULA_PREFIXES: tuple[str, ...] = ("=", "+", "-", "@", "\t", "\r")
_VALID_E164_IN_RE = re.compile(r"^\+91\d{8,12}$")


def escape_formula_injection(value: str | None) -> str:
    """Safely escape spreadsheet formula-injection triggers (=, +, -, @, tab, CR).

    Checks both the start of the string and the left-stripped start to defeat
    whitespace-padded payloads such as '  =CMD|...'.
    """
    if value is None:
        return ""
    text = str(value)
    if not text:
        return ""
    if text[0] in _FORMULA_PREFIXES or text.lstrip()[:1] in ("=", "+", "-", "@"):
        return f"'{text}"
    return text


def sanitize_phone_for_xlsx(phone: str | None) -> str:
    """Return text-safe +91 phone for XLSX written strictly with write_string(num_format='@')."""
    if not phone:
        return ""
    cleaned = str(phone).strip()
    if _VALID_E164_IN_RE.match(cleaned):
        return cleaned
    return escape_formula_injection(cleaned)


def sanitize_phone_for_csv(phone: str | None) -> str:
    """Escape phone for CSV so Excel never interprets +91... as a formula or number."""
    return escape_formula_injection(phone)


def _format_source_and_date(biz: Business) -> str:
    checked_candidates = [
        biz.last_verified_at,
        biz.phone_last_checked_at,
        biz.whatsapp_last_checked_at,
        biz.website_last_checked_at,
        biz.updated_at,
    ]
    latest = next((dt for dt in checked_candidates if dt is not None), None)
    date_str = latest.strftime("%Y-%m-%d") if latest else "unknown"
    sources: list[str] = []
    for ref in biz.source_refs or []:
        if isinstance(ref, dict) and ref.get("source_name"):
            name = str(ref["source_name"])
            if name not in sources:
                sources.append(name)
    if not sources:
        sources = [biz.primary_source]
    label = " + ".join(sources)
    if biz.contains_osm_odbl:
        label += " (ODbL-1.0)"
    return f"{label} | {date_str}"


def _format_city_state(biz: Business) -> str:
    if biz.city and biz.state:
        return f"{biz.city}, {biz.state}"
    return biz.city or biz.state or ""


def _build_xlsx_bytes(
    businesses: list[Business],
    *,
    filters: BusinessFilterParams,
    suppressed_excluded: int,
    exported_at: datetime,
) -> bytes:
    buf = io.BytesIO()
    workbook = xlsxwriter.Workbook(buf, {"in_memory": True, "strings_to_urls": False, "strings_to_formulas": False})

    header_fmt = workbook.add_format(
        {
            "bold": True,
            "font_color": "#FFFFFF",
            "bg_color": "#1E293B",
            "border": 1,
            "border_color": "#334155",
            "align": "left",
            "valign": "vcenter",
            "text_wrap": True,
            "font_size": 10,
        }
    )
    text_fmt = workbook.add_format(
        {"num_format": "@", "valign": "vcenter", "border": 1, "border_color": "#E2E8F0", "font_size": 10}
    )
    text_alt_fmt = workbook.add_format(
        {
            "num_format": "@",
            "valign": "vcenter",
            "bg_color": "#F8FAFC",
            "border": 1,
            "border_color": "#E2E8F0",
            "font_size": 10,
        }
    )
    num_fmt = workbook.add_format(
        {"align": "center", "valign": "vcenter", "border": 1, "border_color": "#E2E8F0", "font_size": 10}
    )
    num_alt_fmt = workbook.add_format(
        {
            "align": "center",
            "valign": "vcenter",
            "bg_color": "#F8FAFC",
            "border": 1,
            "border_color": "#E2E8F0",
            "font_size": 10,
        }
    )
    wrap_fmt = workbook.add_format(
        {
            "num_format": "@",
            "valign": "vcenter",
            "text_wrap": True,
            "border": 1,
            "border_color": "#E2E8F0",
            "font_size": 10,
        }
    )
    wrap_alt_fmt = workbook.add_format(
        {
            "num_format": "@",
            "valign": "vcenter",
            "text_wrap": True,
            "bg_color": "#F8FAFC",
            "border": 1,
            "border_color": "#E2E8F0",
            "font_size": 10,
        }
    )

    ws = workbook.add_worksheet("Businesses")
    ws.set_row(0, 26)

    # Track column widths
    min_widths = [10, 28, 20, 20, 30, 36, 18, 22, 12, 14, 30]
    max_widths = [14, 48, 24, 24, 44, 56, 26, 30, 14, 20, 44]
    col_widths = [max(len(h) + 2, mw) for h, mw in zip(EXPORT_HEADERS, min_widths, strict=False)]

    for col_idx, header in enumerate(EXPORT_HEADERS):
        ws.write_string(0, col_idx, header, header_fmt)

    for row_idx, biz in enumerate(businesses, start=1):
        is_alt = row_idx % 2 == 0
        t_fmt = text_alt_fmt if is_alt else text_fmt
        n_fmt = num_alt_fmt if is_alt else num_fmt
        w_fmt = wrap_alt_fmt if is_alt else wrap_fmt

        values: list[str] = [
            str(row_idx),
            escape_formula_injection(biz.business_name),
            sanitize_phone_for_xlsx(biz.phone_e164),
            sanitize_phone_for_xlsx(biz.whatsapp_e164),
            escape_formula_injection(biz.website_url),
            escape_formula_injection(biz.complete_address),
            escape_formula_injection(biz.locality),
            escape_formula_injection(_format_city_state(biz)),
            escape_formula_injection(biz.pin_code),
            escape_formula_injection(biz.category.title()),
            escape_formula_injection(_format_source_and_date(biz)),
        ]

        ws.write_number(row_idx, 0, row_idx, n_fmt)
        for col_idx in range(1, len(EXPORT_HEADERS)):
            cell_fmt = w_fmt if col_idx == 5 else t_fmt
            ws.write_string(row_idx, col_idx, values[col_idx], cell_fmt)
            col_widths[col_idx] = min(
                max_widths[col_idx],
                max(col_widths[col_idx], len(values[col_idx]) + 2),
            )

    for col_idx, width in enumerate(col_widths):
        ws.set_column(col_idx, col_idx, width)

    last_row = max(len(businesses), 1)
    ws.freeze_panes(1, 0)
    ws.autofilter(0, 0, last_row, len(EXPORT_HEADERS) - 1)

    # Attribution & Export Info sheet
    meta = workbook.add_worksheet("Attribution & Export Info")
    meta_bold = workbook.add_format({"bold": True, "font_size": 10})
    meta_text = workbook.add_format({"num_format": "@", "text_wrap": True, "font_size": 10})
    meta.set_column(0, 0, 28)
    meta.set_column(1, 1, 78)

    contains_odbl = any(b.contains_osm_odbl for b in businesses)
    meta_rows = [
        ("Exported At (UTC)", exported_at.isoformat()),
        ("Total Records Exported", str(len(businesses))),
        ("Suppressed Records Excluded", str(suppressed_excluded)),
        ("Applied Filters", escape_formula_injection(str(filters.to_filter_dict()))),
        ("Sort", f"{filters.sort_by} ({filters.sort_order})"),
        ("Google Maps Scraping", "None — Zero Google Maps scraped data stored or exported."),
        (
            "Overture Maps Attribution",
            "Overture Maps Foundation — CDLA-Permissive-2.0 (https://cdla.dev/permissive-2-0/)",
        ),
        (
            "OpenStreetMap Attribution",
            "© OpenStreetMap contributors — ODbL-1.0 (https://opendatacommons.org/licenses/odbl/1-0/)"
            if contains_odbl
            else "No OpenStreetMap (ODbL-1.0) records included in this export.",
        ),
        (
            "Compliance Notice",
            "Listed business contacts only. To request removal/opt-out, submit POST /api/v1/compliance/removal-requests.",
        ),
    ]
    for idx, (label, val) in enumerate(meta_rows):
        meta.write_string(idx, 0, label, meta_bold)
        meta.write_string(idx, 1, val, meta_text)

    workbook.close()
    return buf.getvalue()


def _build_csv_bytes(businesses: list[Business]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf, quoting=csv.QUOTE_MINIMAL)
    writer.writerow(EXPORT_HEADERS)

    for idx, biz in enumerate(businesses, start=1):
        writer.writerow(
            [
                idx,
                escape_formula_injection(biz.business_name),
                sanitize_phone_for_csv(biz.phone_e164),
                sanitize_phone_for_csv(biz.whatsapp_e164),
                escape_formula_injection(biz.website_url),
                escape_formula_injection(biz.complete_address),
                escape_formula_injection(biz.locality),
                escape_formula_injection(_format_city_state(biz)),
                escape_formula_injection(biz.pin_code),
                escape_formula_injection(biz.category.title()),
                escape_formula_injection(_format_source_and_date(biz)),
            ]
        )

    # UTF-8 BOM improves Excel Windows rendering of Indian Unicode names
    return buf.getvalue().encode("utf-8-sig")


def generate_export(
    session: Session,
    filters: BusinessFilterParams,
    export_format: Literal["xlsx", "csv"],
    *,
    requested_by: str = "anonymous",
    workspace_id: int | None = None,
    actor_user_id: str | None = None,
) -> tuple[bytes, str, str, ExportLog, int, int | None]:
    """Query active businesses, enforce credits if workspace_id is set, build XLSX/CSV, log audit row.

    Returns (file_bytes, filename, media_type, export_log, credits_deducted, credits_remaining).
    """
    max_rows = get_settings().max_export_rows
    businesses, _total, suppressed_excluded = query_businesses(
        session,
        filters,
        paginate=False,
        max_rows=max_rows,
    )

    credits_required = calculate_export_credits(len(businesses)) if workspace_id is not None else 0
    if workspace_id is not None and credits_required > 0:
        current_balance = get_credit_balance(session, workspace_id)
        if current_balance < credits_required:
            raise InsufficientCreditsError(required=credits_required, remaining=current_balance)

    exported_at = datetime.now(timezone.utc)
    if export_format == "xlsx":
        data = _build_xlsx_bytes(
            businesses,
            filters=filters,
            suppressed_excluded=suppressed_excluded,
            exported_at=exported_at,
        )
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        data = _build_csv_bytes(businesses)
        media_type = "text/csv; charset=utf-8"

    included_sources = sorted(
        {
            str(ref.get("source_name"))
            for biz in businesses
            for ref in (biz.source_refs or [])
            if isinstance(ref, dict) and ref.get("source_name")
        }
        | {biz.primary_source for biz in businesses if biz.primary_source}
    )

    sha256_hex = hashlib.sha256(data).hexdigest()
    city_slug = (filters.city or "india").strip().lower().replace(" ", "_")
    cat_slug = (filters.category or "all").strip().lower().replace(" ", "_")
    ts = exported_at.strftime("%Y%m%d_%H%M%S")
    filename = f"businesses_{city_slug}_{cat_slug}_{ts}.{export_format}"

    log_entry = ExportLog(
        workspace_id=workspace_id,
        export_format=export_format,
        requested_by=requested_by,
        filters_applied=filters.to_filter_dict(),
        sort_by=filters.sort_by,
        sort_order=filters.sort_order,
        row_count=len(businesses),
        suppressed_excluded_count=suppressed_excluded,
        included_sources=included_sources,
        file_sha256=sha256_hex,
        file_size_bytes=len(data),
    )
    session.add(log_entry)
    session.flush()

    credits_deducted = 0
    credits_remaining: int | None = None
    if workspace_id is not None:
        credits_remaining = deduct_export_credits(
            session,
            workspace_id=workspace_id,
            cost=credits_required,
            export_log_id=log_entry.id,
            actor_user_id=actor_user_id or requested_by,
            description=f"{export_format.upper()} export ({len(businesses)} rows, log #{log_entry.id})",
        )
        credits_deducted = credits_required

    session.commit()
    session.refresh(log_entry)

    return data, filename, media_type, log_entry, credits_deducted, credits_remaining
