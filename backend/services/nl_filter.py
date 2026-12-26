import json
import logging
import re
from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field

from backend.adapters.locations import (
    CITY_ALIASES,
    INDIA_STATES_AND_UTS,
    REGION_PRESETS,
)
from backend.config import get_settings
from backend.models.schemas import AvailabilityFilter, SortField, SortOrder
from backend.services.normalization import (
    HYDERABAD_PIN_TO_LOCALITY,
    KNOWN_LOCALITIES_BY_CITY,
)

logger = logging.getLogger(__name__)


class NLFilterRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=500)


class NLFilterOutput(BaseModel):
    """Strict validated filter JSON emitted by Gemini or deterministic fallback.

    Never contains generated business facts — only structured DB filter params.
    """

    q: str | None = None
    category: str | None = None
    state: str | None = None
    city: str | None = None
    locality: str | None = None
    pin_code: str | None = None
    website: AvailabilityFilter = "all"
    phone: AvailabilityFilter = "all"
    whatsapp: AvailabilityFilter = "all"
    verified_only: bool = False
    exclude_odbl: bool = False
    sort_by: SortField | None = None
    sort_order: SortOrder | None = None


class FilterChip(BaseModel):
    key: str
    label: str


class NLFilterResponse(BaseModel):
    query: str
    engine: Literal["gemini", "deterministic_fallback"]
    filters: NLFilterOutput
    applied_chips: list[FilterChip] = Field(default_factory=list)
    warning: str | None = None


_CITY_LOOKUP: dict[str, tuple[str, str]] = {
    preset.city.lower(): (preset.city, preset.state)
    for preset in REGION_PRESETS.values()
    if preset.city and preset.state
}
for _alias, _slug in CITY_ALIASES.items():
    if _slug in REGION_PRESETS:
        _preset = REGION_PRESETS[_slug]
        if _preset.city and _preset.state:
            _CITY_LOOKUP[_alias.lower()] = (_preset.city, _preset.state)

# Full 28 States + 8 UTs lookup (multi-word & full names; skip 2-letter ISO codes in prose)
_STATE_PROSE_LOOKUP: dict[str, str] = {}
for _st in INDIA_STATES_AND_UTS.values():
    _STATE_PROSE_LOOKUP[_st.name.lower()] = _st.name
    _STATE_PROSE_LOOKUP[_st.name.lower().replace(" and ", " & ")] = _st.name
    for _al in _st.aliases:
        if len(_al) >= 4:
            _STATE_PROSE_LOOKUP[_al.lower()] = _st.name

_HYD_LOCALITIES: list[str] = sorted(
    {
        *KNOWN_LOCALITIES_BY_CITY.get("hyderabad", ()),
        *HYDERABAD_PIN_TO_LOCALITY.values(),
    },
    key=len,
    reverse=True,
)

_PIN_RE = re.compile(r"\b([1-9]\d{5})\b")
_NEGATION_WORDS = r"(?:without|no|missing|lack(?:s|ing)?|don'?t\s+have|doesn'?t\s+have|do\s+not\s+have|does\s+not\s+have|not\s+having|no\s+listed)"
_POSITIVE_WORDS = r"(?:with|has|have|having|listed|only|available|found)"

_NOISE_WORDS: frozenset[str] = frozenset(
    {
        "a",
        "an",
        "the",
        "in",
        "at",
        "on",
        "of",
        "for",
        "to",
        "from",
        "near",
        "and",
        "or",
        "that",
        "which",
        "who",
        "are",
        "is",
        "me",
        "show",
        "find",
        "list",
        "get",
        "give",
        "search",
        "all",
        "any",
        "have",
        "has",
        "having",
        "with",
        "without",
        "no",
        "not",
        "missing",
        "listed",
        "only",
        "verified",
        "contact",
        "contacts",
        "business",
        "businesses",
        "place",
        "places",
        "available",
        "found",
        "exclude",
        "excluding",
        "sort",
        "sorted",
        "by",
        "order",
        "pin",
        "pincode",
        "code",
        "number",
        "numbers",
        "details",
        "do",
        "does",
        "dont",
        "doesnt",
        "didn",
        "their",
        "them",
        "odbl",
        "osm",
        "openstreetmap",
        "website",
        "websites",
        "site",
        "sites",
        "web",
        "url",
        "phone",
        "phones",
        "mobile",
        "mobiles",
        "telephone",
        "whatsapp",
        "wa",
        "cafe",
        "cafes",
        "coffee",
        "tea",
        "gym",
        "gyms",
        "fitness",
        "yoga",
        "crossfit",
        "restaurant",
        "restaurants",
        "eatery",
        "dining",
        "diner",
        "bistro",
        "clinic",
        "clinics",
        "hospital",
        "doctor",
        "doctors",
        "dentist",
        "dental",
        "medical",
        "salon",
        "salons",
        "spa",
        "parlor",
        "parlour",
        "barber",
        "beauty",
        "hotel",
        "hotels",
        "resort",
        "lodge",
        "hostel",
        "inn",
        "studio",
        "center",
        "centre",
        "last",
        "newest",
        "latest",
        "oldest",
        "name",
        "location",
        "category",
    }
)


def _match_availability(text: str, noun_pattern: str) -> AvailabilityFilter:
    neg_pat = re.compile(
        rf"\b{_NEGATION_WORDS}\s+(?:a\s+|an\s+|any\s+|listed\s+|official\s+|working\s+)?(?:{noun_pattern})\b",
        re.IGNORECASE,
    )
    if neg_pat.search(text):
        return "none"

    pos_pat = re.compile(
        rf"\b{_POSITIVE_WORDS}\s+(?:a\s+|an\s+|any\s+|listed\s+|official\s+|working\s+)?(?:{noun_pattern})\b",
        re.IGNORECASE,
    )
    if pos_pat.search(text):
        return "found"

    # Also catch trailing negation like "website none" / "no website" handled above
    if re.search(rf"\b(?:{noun_pattern})\s*:\s*(?:none|missing|no)\b", text, re.IGNORECASE):
        return "none"
    if re.search(rf"\b(?:{noun_pattern})\s*:\s*(?:found|yes|listed)\b", text, re.IGNORECASE):
        return "found"

    return "all"


def parse_deterministic_nl_filter(query: str) -> NLFilterOutput:
    """Rule-based NL-to-filter parser used when GEMINI_API_KEY is unset or unavailable."""
    raw = query.strip()
    lower = raw.lower().replace("café", "cafe").replace("cafés", "cafes")
    residual = lower

    out = NLFilterOutput()

    # 1. PIN code
    pin_match = _PIN_RE.search(lower)
    if pin_match:
        out.pin_code = pin_match.group(1)
        residual = residual.replace(out.pin_code, " ")
        if out.pin_code in HYDERABAD_PIN_TO_LOCALITY:
            out.city = "Hyderabad"
            out.state = "Telangana"

    # 2. Category
    if re.search(r"\b(cafes?|coffee\s+shops?|coffee|espresso|tea\s+rooms?)\b", lower):
        out.category = "cafe"
    elif re.search(r"\b(gyms?|fitness(?:\s+cent(?:er|re)s?)?|yoga|crossfit|pilates|health\s+clubs?)\b", lower):
        out.category = "gym"
    elif re.search(r"\b(restaurants?|eateries|eatery|diner|bistro|fine\s+dining)\b", lower):
        out.category = "restaurant"
    elif re.search(r"\b(clinics?|dentists?|dental|doctors?|polyclinics?|medical\s+cent(?:er|re)s?)\b", lower):
        out.category = "clinic"
    elif re.search(r"\b(salons?|barbers?(?:\s+shops?)?|beauty\s+parlo(?:u)?rs?|spas?)\b", lower):
        out.category = "salon"
    elif re.search(r"\b(hotels?|resorts?|guest\s+houses?|lodges?|hostels?|motels?|inns?)\b", lower):
        out.category = "hotel"

    # 3. State / UT (check longest state names first so "Madhya Pradesh" -> state="Madhya Pradesh")
    matched_state: str | None = None
    for state_key in sorted(_STATE_PROSE_LOOKUP.keys(), key=len, reverse=True):
        pat = re.compile(rf"\b{re.escape(state_key)}\b", re.IGNORECASE)
        if pat.search(lower):
            matched_state = _STATE_PROSE_LOOKUP[state_key]
            out.state = matched_state
            residual = pat.sub(" ", residual)
            break

    # 3b. City (matches 55+ Indian cities; avoid setting city="Delhi" if only state="Delhi" matched)
    for city_key in sorted(_CITY_LOOKUP.keys(), key=len, reverse=True):
        if matched_state and city_key == matched_state.lower() and city_key in ("delhi", "chandigarh", "puducherry"):
            continue
        pat = re.compile(rf"\b{re.escape(city_key)}\b", re.IGNORECASE)
        if pat.search(lower):
            city_name, state_name = _CITY_LOOKUP[city_key]
            out.city = city_name
            out.state = state_name
            residual = pat.sub(" ", residual)
            break

    # 4. Locality (Hyderabad areas)
    for area in _HYD_LOCALITIES:
        pat = re.compile(rf"\b{re.escape(area.lower())}\b", re.IGNORECASE)
        if pat.search(lower):
            out.locality = area
            if not out.city:
                out.city = "Hyderabad"
                out.state = "Telangana"
            residual = pat.sub(" ", residual)
            break

    # 5. Contact availability filters (negation-aware)
    out.website = _match_availability(lower, r"websites?|web\s*sites?|urls?|sites?")
    out.phone = _match_availability(lower, r"phones?|mobiles?|phone\s+numbers?|mobile\s+numbers?|numbers?|telephone")
    out.whatsapp = _match_availability(lower, r"whatsapp(?:\s+numbers?|\s+links?)?|wa\.me")

    # Single bare mention of "whatsapp" without negation implies "found"
    if out.whatsapp == "all" and re.search(r"\b(whatsapp|wa\.me)\b", lower):
        out.whatsapp = "found"

    # 6. Compliance & verification flags
    if re.search(r"\bverified(?:\s+contacts?|\s+only)?\b", lower):
        out.verified_only = True
    if re.search(r"\b(exclude|without|no)\s+(?:osm|odbl|openstreetmap)\b", lower):
        out.exclude_odbl = True

    # 7. Sort hints
    if re.search(r"\b(last\s+verified|recently\s+verified|newest|latest)\b", lower):
        out.sort_by = "last_verified_date"
        out.sort_order = "desc"
    elif re.search(r"\b(oldest\s+verified)\b", lower):
        out.sort_by = "last_verified_date"
        out.sort_order = "asc"

    # 8. Residual meaningful keyword(s) -> q
    tokens = re.findall(r"[a-z0-9]+", residual)
    kept = [t for t in tokens if len(t) >= 3 and t not in _NOISE_WORDS]
    if kept:
        out.q = " ".join(kept)

    return out


def build_filter_chips(filters: NLFilterOutput) -> list[FilterChip]:
    chips: list[FilterChip] = []
    if filters.category:
        chips.append(FilterChip(key="category", label=f"Category: {filters.category.title()}"))
    if filters.city:
        chips.append(FilterChip(key="city", label=f"City: {filters.city}"))
    if filters.state:
        chips.append(FilterChip(key="state", label=f"State: {filters.state}"))
    if filters.locality:
        chips.append(FilterChip(key="locality", label=f"Locality: {filters.locality}"))
    if filters.pin_code:
        chips.append(FilterChip(key="pin_code", label=f"PIN: {filters.pin_code}"))
    if filters.website != "all":
        chips.append(
            FilterChip(
                key="website",
                label="Website: Found" if filters.website == "found" else "No Website",
            )
        )
    if filters.phone != "all":
        chips.append(
            FilterChip(
                key="phone",
                label="Phone: Found" if filters.phone == "found" else "No Phone",
            )
        )
    if filters.whatsapp != "all":
        chips.append(
            FilterChip(
                key="whatsapp",
                label="WhatsApp: Found" if filters.whatsapp == "found" else "No WhatsApp",
            )
        )
    if filters.verified_only:
        chips.append(FilterChip(key="verified_only", label="Verified Contact Only"))
    if filters.exclude_odbl:
        chips.append(FilterChip(key="exclude_odbl", label="Exclude OSM/ODbL"))
    if filters.q:
        chips.append(FilterChip(key="q", label=f'Keyword: "{filters.q}"'))
    if filters.sort_by:
        order = filters.sort_order or "asc"
        chips.append(FilterChip(key="sort_by", label=f"Sort: {filters.sort_by} ({order})"))
    return chips


_GEMINI_SYSTEM_PROMPT = """You are a strict filter-translation helper for an India Business Directory.
Convert the user's natural-language search query into JSON matching this exact schema:
{
  "q": string or null,
  "category": "cafe" | "gym" | "restaurant" | "clinic" | "salon" | "hotel" | null,
  "state": string or null,
  "city": string or null,
  "locality": string or null,
  "pin_code": 6-digit string or null,
  "website": "all" | "found" | "none",
  "phone": "all" | "found" | "none",
  "whatsapp": "all" | "found" | "none",
  "verified_only": boolean,
  "exclude_odbl": boolean,
  "sort_by": "business_name" | "location" | "category" | "website_availability" | "last_verified_date" | "rating" | "reviews" | null,
  "sort_order": "asc" | "desc" | null
}
Rules:
- NEVER invent, guess, or include any business names, phones, addresses, or facts.
- Only return JSON; no markdown fences or explanation.
- For "without a website", set website="none". For "with a listed phone", set phone="found".
- Recognize ALL 28 Indian states and 8 Union Territories (e.g. "Madhya Pradesh", "Maharashtra", "Karnataka", "Tamil Nadu", "Telangana", "Uttar Pradesh", "Gujarat", "Rajasthan", "West Bengal", "Kerala", "Delhi", "Jammu and Kashmir", etc.).
- For state-only queries like "verified businesses in madhya pradesh", set state="Madhya Pradesh", city=null, q=null (NEVER put the state name into q).
- For Hyderabad neighborhoods (e.g. Kokapet, Madhapur, Gachibowli, Jubilee Hills, Banjara Hills, Kondapur, Kukatpally, Manikonda), set locality to the neighborhood and city="Hyderabad", state="Telangana".
- Only set q for explicit brand/keyword searches not already captured by structured filters.
"""


def _extract_gemini_json(payload: dict[str, Any]) -> dict[str, Any]:
    candidates = payload.get("candidates") or []
    if not candidates:
        raise ValueError("Gemini response contained no candidates")
    parts = (candidates[0].get("content") or {}).get("parts") or []
    if not parts or "text" not in parts[0]:
        raise ValueError("Gemini response contained no text part")
    raw_text = str(parts[0]["text"]).strip()
    # Strip markdown code fences if present
    if raw_text.startswith("```"):
        raw_text = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text, flags=re.IGNORECASE).strip()
    parsed = json.loads(raw_text)
    if not isinstance(parsed, dict):
        raise ValueError("Gemini JSON output was not an object")
    return parsed


def translate_nl_query(
    query: str,
    *,
    api_key: str | None = None,
    model: str | None = None,
    http_client: httpx.Client | None = None,
) -> NLFilterResponse:
    """Translate natural-language query into validated filter JSON via Gemini or fallback."""
    settings = get_settings()
    key = (api_key if api_key is not None else settings.gemini_api_key).strip()
    target_model = (model or settings.gemini_model).strip()

    if not key:
        filters = parse_deterministic_nl_filter(query)
        return NLFilterResponse(
            query=query,
            engine="deterministic_fallback",
            filters=filters,
            applied_chips=build_filter_chips(filters),
            warning="GEMINI_API_KEY is not configured; used deterministic keyword fallback.",
        )

    endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{target_model}:generateContent"
    body = {
        "system_instruction": {"parts": [{"text": _GEMINI_SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": query.strip()}]}],
        "generationConfig": {
            "temperature": 0.0,
            "responseMimeType": "application/json",
        },
    }

    owns_client = http_client is None
    client = http_client or httpx.Client(timeout=15.0)
    try:
        resp = client.post(
            endpoint,
            headers={"x-goog-api-key": key},
            json=body,
        )
        resp.raise_for_status()
        parsed_dict = _extract_gemini_json(resp.json())
        filters = NLFilterOutput.model_validate(parsed_dict)
        return NLFilterResponse(
            query=query,
            engine="gemini",
            filters=filters,
            applied_chips=build_filter_chips(filters),
        )
    except httpx.HTTPStatusError as exc:
        status_code = exc.response.status_code
        snippet = exc.response.text.replace(key, "[REDACTED]").replace("\n", " ").strip()[:400]
        logger.warning(
            "Gemini NL-to-filter HTTP %s (model=%s): %s; falling back to deterministic parser",
            status_code,
            target_model,
            snippet,
        )
        filters = parse_deterministic_nl_filter(query)
        return NLFilterResponse(
            query=query,
            engine="deterministic_fallback",
            filters=filters,
            applied_chips=build_filter_chips(filters),
            warning=f"Gemini unavailable (HTTP {status_code}); used deterministic fallback.",
        )
    except Exception as exc:
        safe_err = str(exc).replace(key, "[REDACTED]")
        logger.warning(
            "Gemini NL-to-filter failed (model=%s, %s: %s); falling back to deterministic parser",
            target_model,
            type(exc).__name__,
            safe_err,
        )
        filters = parse_deterministic_nl_filter(query)
        return NLFilterResponse(
            query=query,
            engine="deterministic_fallback",
            filters=filters,
            applied_chips=build_filter_chips(filters),
            warning=f"Gemini unavailable ({type(exc).__name__}); used deterministic fallback.",
        )
    finally:
        if owns_client:
            client.close()
