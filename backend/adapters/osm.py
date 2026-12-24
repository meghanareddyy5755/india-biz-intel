import logging
from datetime import datetime, timezone
from typing import Any

import httpx

from backend.adapters.base import CanonicalPlace, SourceAdapter
from backend.adapters.locations import (
    CATEGORY_DEFINITIONS,
    RegionConfig,
    map_osm_tags_to_canonical,
)
from backend.config import get_settings

logger = logging.getLogger(__name__)


def _split_osm_values(raw: str | None) -> list[str]:
    if not raw:
        return []
    parts = [p.strip() for p in raw.replace(";", ",").split(",")]
    return [p for p in parts if p]


def _dedup_preserve_order(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        key = item.strip()
        if key and key.lower() not in seen:
            seen.add(key.lower())
            out.append(key)
    return out


class OsmOverpassAdapter(SourceAdapter):
    """OpenStreetMap Overpass API adapter emitting ODbL-1.0 attributed records.

    Records are stored strictly in `raw_osm_places` (separate from Overture).
    """

    source_name = "osm"
    license_name = "ODbL-1.0"
    license_url = "https://opendatacommons.org/licenses/odbl/1-0/"
    attribution_text = "© OpenStreetMap contributors"

    def __init__(
        self,
        *,
        overpass_url: str | None = None,
        fallback_url: str | None = None,
        user_agent: str | None = None,
        timeout_seconds: int | None = None,
    ) -> None:
        settings = get_settings()
        self.overpass_url = overpass_url or settings.osm_overpass_url
        self.fallback_url = fallback_url or settings.osm_overpass_fallback_url
        self.user_agent = user_agent or settings.osm_user_agent
        self.timeout_seconds = timeout_seconds or settings.osm_request_timeout_seconds

    def build_overpass_query(self, region: RegionConfig, categories: list[str]) -> str:
        south, west, north, east = region.overpass_bbox
        bbox_str = f"{south},{west},{north},{east}"

        selector_lines: list[str] = []
        for cat in categories:
            definition = CATEGORY_DEFINITIONS.get(cat.strip().lower())
            if not definition:
                continue
            for key, value in definition.osm_selectors:
                selector_lines.append(f'  nwr["{key}"="{value}"]({bbox_str});')

        body = "\n".join(selector_lines)
        return f"""[out:json][timeout:{self.timeout_seconds}];
(
{body}
);
out center tags meta;"""

    def _fetch_json(self, query: str) -> dict[str, Any]:
        endpoints = [self.overpass_url]
        if self.fallback_url and self.fallback_url != self.overpass_url:
            endpoints.append(self.fallback_url)

        headers = {"User-Agent": self.user_agent}
        last_error: Exception | None = None

        for endpoint in endpoints:
            try:
                logger.info("Querying OSM Overpass endpoint: %s", endpoint)
                with httpx.Client(timeout=float(self.timeout_seconds) + 15.0) as client:
                    resp = client.post(endpoint, data={"data": query}, headers=headers)
                    resp.raise_for_status()
                    return resp.json()
            except Exception as exc:
                logger.warning("Overpass endpoint %s failed: %s", endpoint, exc)
                last_error = exc

        raise RuntimeError(f"All OSM Overpass endpoints failed: {last_error}")

    @staticmethod
    def _compose_address(tags: dict[str, str]) -> str | None:
        full = tags.get("addr:full")
        if full:
            return full.strip()
        parts = [
            tags.get("addr:housenumber"),
            tags.get("addr:housename"),
            tags.get("addr:street"),
            tags.get("addr:suburb") or tags.get("addr:neighbourhood"),
            tags.get("addr:district"),
            tags.get("addr:city"),
            tags.get("addr:postcode"),
        ]
        cleaned = [p.strip() for p in parts if p and p.strip()]
        return ", ".join(cleaned) if cleaned else None

    @staticmethod
    def _parse_timestamp(raw_ts: str | None) -> datetime | None:
        if not raw_ts:
            return None
        try:
            return datetime.fromisoformat(raw_ts.replace("Z", "+00:00"))
        except ValueError:
            return None

    def fetch(self, region: RegionConfig, categories: list[str]) -> list[CanonicalPlace]:
        query = self.build_overpass_query(region, categories)
        payload = self._fetch_json(query)
        elements = payload.get("elements", [])

        allowed_categories = {c.strip().lower() for c in categories}
        now = datetime.now(timezone.utc)
        places: list[CanonicalPlace] = []

        for elem in elements:
            osm_type = elem.get("type")
            osm_id = elem.get("id")
            if osm_type not in ("node", "way", "relation") or osm_id is None:
                continue

            tags: dict[str, str] = {
                str(k): str(v) for k, v in (elem.get("tags") or {}).items()
            }
            name = (tags.get("name") or tags.get("name:en") or "").strip()
            if not name:
                continue

            canonical, matched_tag = map_osm_tags_to_canonical(tags)
            if canonical is None or canonical not in allowed_categories:
                continue

            lat = elem.get("lat")
            lon = elem.get("lon")
            if lat is None or lon is None:
                center = elem.get("center") or {}
                lat = center.get("lat")
                lon = center.get("lon")

            phones = _dedup_preserve_order(
                _split_osm_values(tags.get("phone"))
                + _split_osm_values(tags.get("contact:phone"))
                + _split_osm_values(tags.get("contact:mobile"))
                + _split_osm_values(tags.get("mobile"))
            )
            websites = _dedup_preserve_order(
                _split_osm_values(tags.get("website"))
                + _split_osm_values(tags.get("contact:website"))
                + _split_osm_values(tags.get("url"))
            )
            emails = _dedup_preserve_order(
                _split_osm_values(tags.get("email"))
                + _split_osm_values(tags.get("contact:email"))
            )
            socials = _dedup_preserve_order(
                _split_osm_values(tags.get("contact:instagram"))
                + _split_osm_values(tags.get("contact:facebook"))
                + _split_osm_values(tags.get("contact:twitter"))
            )
            whatsapp_raw = (
                tags.get("contact:whatsapp") or tags.get("whatsapp") or None
            )

            locality = (
                tags.get("addr:suburb")
                or tags.get("addr:neighbourhood")
                or tags.get("addr:quarter")
                or tags.get("addr:place")
                or None
            )

            places.append(
                CanonicalPlace(
                    source_name=self.source_name,
                    source_record_id=f"{osm_type}/{osm_id}",
                    source_url=f"https://www.openstreetmap.org/{osm_type}/{osm_id}",
                    license_name=self.license_name,
                    license_url=self.license_url,
                    attribution_text=self.attribution_text,
                    is_odbl=True,
                    name=name,
                    canonical_category=canonical,
                    raw_category=matched_tag,
                    basic_category=canonical,
                    address_freeform=self._compose_address(tags),
                    locality=locality.strip() if locality else None,
                    city=region.city or region.state or "India",
                    state=region.state or "India",
                    postcode=(tags.get("addr:postcode") or "").strip() or None,
                    country="IN",
                    latitude=float(lat) if lat is not None else None,
                    longitude=float(lon) if lon is not None else None,
                    phones=phones,
                    whatsapp_raw=whatsapp_raw.strip() if whatsapp_raw else None,
                    websites=websites,
                    socials=socials,
                    emails=emails,
                    source_timestamp=self._parse_timestamp(elem.get("timestamp")),
                    raw_payload=tags,
                    checked_at=now,
                )
            )

        logger.info("OSM Overpass adapter returned %d records for %s", len(places), region.slug)
        return places
