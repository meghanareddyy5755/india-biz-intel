from dataclasses import dataclass
from difflib import SequenceMatcher
from datetime import datetime

from backend.db.models import Business
from backend.services.normalization import (
    haversine_meters,
    is_aggregator_domain,
    normalize_name,
)

# Stop-words ignored when comparing business names so "Cafe" doesn't dominate similarity
_NAME_STOPWORDS: frozenset[str] = frozenset(
    {
        "the",
        "and",
        "of",
        "in",
        "at",
        "cafe",
        "coffee",
        "shop",
        "house",
        "gym",
        "fitness",
        "center",
        "centre",
        "club",
        "studio",
        "hyderabad",
        "india",
        "pvt",
        "ltd",
        "private",
        "limited",
    }
)


@dataclass(slots=True)
class CandidateRecord:
    """Lightweight normalized representation used for deduplication comparisons."""

    business_name: str
    normalized_name: str
    category: str
    latitude: float | None
    longitude: float | None
    phone_e164: str | None = None
    whatsapp_e164: str | None = None
    email: str | None = None
    website_url: str | None = None
    website_domain: str | None = None
    complete_address: str | None = None
    locality: str | None = None
    city: str = ""
    state: str = ""
    pin_code: str | None = None
    sub_category: str | None = None
    source_name: str = ""
    source_record_id: str = ""
    source_url: str | None = None
    license_name: str = ""
    attribution_text: str = ""
    is_odbl: bool = False
    checked_at: datetime | None = None
    raw_table_id: int | None = None


def token_name_similarity(norm_a: str, norm_b: str) -> float:
    """Combine token Jaccard overlap and SequenceMatcher ratio."""
    if not norm_a or not norm_b:
        return 0.0
    if norm_a == norm_b:
        return 1.0

    seq_ratio = SequenceMatcher(None, norm_a, norm_b).ratio()

    tokens_a = {t for t in norm_a.split() if t not in _NAME_STOPWORDS} or set(norm_a.split())
    tokens_b = {t for t in norm_b.split() if t not in _NAME_STOPWORDS} or set(norm_b.split())
    if not tokens_a or not tokens_b:
        return seq_ratio

    overlap = len(tokens_a & tokens_b)
    union = len(tokens_a | tokens_b)
    jaccard = overlap / union if union else 0.0

    return max(seq_ratio, 0.55 * jaccard + 0.45 * seq_ratio)


def _clean_core_name(norm_name: str) -> str:
    tokens = [t for t in norm_name.split() if t not in _NAME_STOPWORDS]
    return " ".join(tokens) if tokens else norm_name


def are_records_duplicate(
    existing: CandidateRecord,
    incoming: CandidateRecord,
) -> tuple[bool, str]:
    """Determine if two business records represent the same physical location.

    Important: Franchise branches > 300-500m apart sharing a central helpline
    are deliberately NOT merged.
    """
    if existing.category and incoming.category and existing.category != incoming.category:
        return False, "different_category"

    distance_m = haversine_meters(
        existing.latitude,
        existing.longitude,
        incoming.latitude,
        incoming.longitude,
    )
    sim = token_name_similarity(existing.normalized_name, incoming.normalized_name)

    # Rule 1: Exact phone match within proximity (prevents merging distant franchise branches)
    if existing.phone_e164 and incoming.phone_e164 and existing.phone_e164 == incoming.phone_e164:
        if distance_m is not None:
            if distance_m <= 300.0:
                return True, "phone_and_proximity_300m"
            if distance_m <= 500.0 and sim >= 0.85:
                return True, "phone_name_and_proximity_500m"
        elif sim >= 0.85:
            return True, "phone_and_name_no_coords"

    # Rule 2: Exact non-aggregator website domain within 300m
    if (
        existing.website_domain
        and incoming.website_domain
        and existing.website_domain == incoming.website_domain
        and not is_aggregator_domain(existing.website_domain)
    ):
        if distance_m is not None and distance_m <= 300.0:
            return True, "website_domain_and_proximity_300m"
        if distance_m is None and sim >= 0.85:
            return True, "website_domain_and_name_no_coords"

    # Rule 3: Close spatial proximity (<= 120m) + strong name similarity or clean substring
    if distance_m is not None and distance_m <= 120.0:
        if sim >= 0.82:
            return True, "spatial_120m_and_name_similarity"
        core_a = _clean_core_name(existing.normalized_name)
        core_b = _clean_core_name(incoming.normalized_name)
        if len(core_a) >= 5 and len(core_b) >= 5:
            if core_a in core_b or core_b in core_a:
                return True, "spatial_120m_and_core_substring"

    # Rule 4: Identical normalized name with no coordinates in the same locality & city
    if (
        distance_m is None
        and existing.normalized_name
        and existing.normalized_name == incoming.normalized_name
        and existing.locality
        and incoming.locality
        and normalize_name(existing.locality) == normalize_name(incoming.locality)
        and normalize_name(existing.city) == normalize_name(incoming.city)
    ):
        return True, "exact_name_locality_city_no_coords"

    return False, "distinct"


def merge_into_business(biz: Business, incoming: CandidateRecord) -> bool:
    """Merge missing attributes from `incoming` into `biz` preserving per-field provenance.

    Returns True if any attribute or source reference was added/updated.
    """
    changed = False

    # Link raw source table FK
    if incoming.source_name == "overture_maps" and biz.overture_record_id is None and incoming.raw_table_id is not None:
        biz.overture_record_id = incoming.raw_table_id
        changed = True
    if incoming.source_name == "osm" and biz.osm_record_id is None and incoming.raw_table_id is not None:
        biz.osm_record_id = incoming.raw_table_id
        changed = True
    if (
        incoming.source_name == "foursquare_os"
        and biz.foursquare_record_id is None
        and incoming.raw_table_id is not None
    ):
        biz.foursquare_record_id = incoming.raw_table_id
        changed = True

    # Track source reference & license/ODbL metadata
    refs = list(biz.source_refs or [])
    ref_exists = any(
        isinstance(r, dict)
        and r.get("source_name") == incoming.source_name
        and r.get("source_record_id") == incoming.source_record_id
        for r in refs
    )
    if not ref_exists and incoming.source_record_id:
        refs.append(
            {
                "source_name": incoming.source_name,
                "source_record_id": incoming.source_record_id,
                "source_url": incoming.source_url,
                "license_name": incoming.license_name,
                "checked_at": incoming.checked_at.isoformat() if incoming.checked_at else None,
            }
        )
        biz.source_refs = refs
        changed = True

    if incoming.is_odbl and not biz.contains_osm_odbl:
        biz.contains_osm_odbl = True
        if incoming.attribution_text not in (biz.attribution_text or ""):
            biz.attribution_text = f"{biz.attribution_text}; {incoming.attribution_text}".strip("; ")
        if incoming.license_name not in (biz.source_license or ""):
            biz.source_license = f"{biz.source_license}; {incoming.license_name}".strip("; ")
        changed = True

    # Fill missing descriptive/location fields (prefer richer non-null values)
    if not biz.sub_category and incoming.sub_category:
        biz.sub_category = incoming.sub_category
        changed = True
    if (not biz.complete_address or len(biz.complete_address) < 10) and incoming.complete_address:
        if not biz.complete_address or len(incoming.complete_address) > len(biz.complete_address):
            biz.complete_address = incoming.complete_address
            changed = True
    if not biz.locality and incoming.locality:
        biz.locality = incoming.locality
        changed = True
    if not biz.pin_code and incoming.pin_code:
        biz.pin_code = incoming.pin_code
        changed = True
    if biz.latitude is None and incoming.latitude is not None:
        biz.latitude = incoming.latitude
        biz.longitude = incoming.longitude
        changed = True

    # Fill missing contact fields with strict per-field provenance
    if not biz.phone_e164 and incoming.phone_e164:
        biz.phone_e164 = incoming.phone_e164
        biz.phone_source = incoming.source_name
        biz.phone_source_url = incoming.source_url
        biz.phone_last_checked_at = incoming.checked_at
        changed = True

    if not biz.whatsapp_e164 and incoming.whatsapp_e164:
        biz.whatsapp_e164 = incoming.whatsapp_e164
        biz.whatsapp_source = incoming.source_name
        biz.whatsapp_source_url = incoming.source_url
        biz.whatsapp_last_checked_at = incoming.checked_at
        changed = True

    if not biz.email and incoming.email:
        biz.email = incoming.email
        biz.email_source = incoming.source_name
        biz.email_source_url = incoming.source_url
        biz.email_last_checked_at = incoming.checked_at
        changed = True

    if not biz.website_url and incoming.website_url:
        biz.website_url = incoming.website_url
        biz.website_domain = incoming.website_domain
        biz.website_source = incoming.source_name
        biz.website_source_url = incoming.source_url
        biz.website_last_checked_at = incoming.checked_at
        changed = True

    return changed
