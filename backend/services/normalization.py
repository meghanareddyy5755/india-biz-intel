import math
import re
from urllib.parse import parse_qs, urlparse

# Common aggregator / social domains excluded from website-domain deduplication
AGGREGATOR_DOMAINS: frozenset[str] = frozenset(
    {
        "instagram.com",
        "facebook.com",
        "m.facebook.com",
        "fb.com",
        "zomato.com",
        "zoma.to",
        "swiggy.com",
        "linktr.ee",
        "justdial.com",
        "sulekha.com",
        "indiamart.com",
        "google.com",
        "maps.google.com",
        "g.page",
        "goo.gl",
        "maps.app.goo.gl",
        "twitter.com",
        "x.com",
        "youtube.com",
        "youtu.be",
        "linkedin.com",
        "pinterest.com",
        "in.pinterest.com",
        "tiktok.com",
        "foursquare.com",
        "bit.ly",
        "tinyurl.com",
        "wa.me",
        "api.whatsapp.com",
        "whatsapp.com",
        "bookmyshow.com",
        "magicpin.in",
        "dineout.co.in",
        "eazydiner.com",
        "tripadvisor.in",
        "tripadvisor.com",
        "yelp.com",
        "yelp.in",
    }
)

# Official Hyderabad PIN-code-to-locality fallback mapping (used ONLY when
# explicit locality and address neighborhood text are absent).
HYDERABAD_PIN_TO_LOCALITY: dict[str, str] = {
    "500075": "Kokapet",
    "500081": "Madhapur",
    "500032": "Gachibowli",
    "500033": "Jubilee Hills",
    "500034": "Banjara Hills",
    "500084": "Kondapur",
    "500072": "Kukatpally",
    "500089": "Manikonda",
    "500001": "Abids",
    "500002": "Charminar",
    "500003": "Secunderabad",
    "500004": "Khairatabad",
    "500005": "Yakutpura",
    "500006": "Karwan",
    "500008": "Tolichowki",
    "500013": "Amberpet",
    "500016": "Begumpet",
    "500018": "Sanath Nagar",
    "500019": "Lingampally",
    "500020": "Chikkadpally",
    "500028": "Mehdipatnam",
    "500029": "Himayatnagar",
    "500035": "Saroornagar",
    "500036": "Malakpet",
    "500038": "SR Nagar",
    "500039": "Uppal",
    "500044": "Vidyanagar",
    "500045": "Jubilee Hills",
    "500048": "Attapur",
    "500049": "Miyapur",
    "500050": "Chandanagar",
    "500060": "Dilsukhnagar",
    "500062": "Sainikpuri",
    "500064": "Bahadurpura",
    "500068": "Nagole",
    "500070": "Vanasthalipuram",
    "500073": "Ameerpet",
    "500074": "LB Nagar",
    "500082": "Somajiguda",
    "500085": "KPHB",
    "500090": "Nizampet",
}

# Extensible India-wide PIN-to-locality fallback map
PIN_CODE_TO_LOCALITY: dict[str, str] = {
    **HYDERABAD_PIN_TO_LOCALITY,
}

# Exact 6-digit India Post overrides for small Union Territories
PIN_EXACT_TO_STATE: dict[str, str] = {
    "682551": "Lakshadweep",
    "682552": "Lakshadweep",
    "682553": "Lakshadweep",
    "682554": "Lakshadweep",
    "682555": "Lakshadweep",
    "682556": "Lakshadweep",
    "682557": "Lakshadweep",
    "682558": "Lakshadweep",
    "682559": "Lakshadweep",
    "396191": "Dadra and Nagar Haveli and Daman and Diu",
    "396193": "Dadra and Nagar Haveli and Daman and Diu",
    "396210": "Dadra and Nagar Haveli and Daman and Diu",
    "396220": "Dadra and Nagar Haveli and Daman and Diu",
    "396230": "Dadra and Nagar Haveli and Daman and Diu",
    "396240": "Dadra and Nagar Haveli and Daman and Diu",
    "396520": "Dadra and Nagar Haveli and Daman and Diu",
    "362520": "Dadra and Nagar Haveli and Daman and Diu",
}

# 3-digit India Post overrides for UTs and split postal circles (checked before 2-digit map)
PIN_PREFIX_3_TO_STATE: dict[str, str] = {
    "160": "Chandigarh",
    "194": "Ladakh",
    "246": "Uttarakhand",
    "248": "Uttarakhand",
    "249": "Uttarakhand",
    "263": "Uttarakhand",
    "403": "Goa",
    "605": "Puducherry",
    "737": "Sikkim",
    "744": "Andaman and Nicobar Islands",
    "790": "Arunachal Pradesh",
    "791": "Arunachal Pradesh",
    "792": "Arunachal Pradesh",
    "793": "Meghalaya",
    "794": "Meghalaya",
    "795": "Manipur",
    "796": "Mizoram",
    "797": "Nagaland",
    "798": "Nagaland",
    "799": "Tripura",
    "814": "Jharkhand",
    "815": "Jharkhand",
    "816": "Jharkhand",
    "825": "Jharkhand",
    "826": "Jharkhand",
    "827": "Jharkhand",
    "828": "Jharkhand",
    "829": "Jharkhand",
}

# Complete 2-digit India Post PIN-prefix to State/UT allocation (excluding APS 90-99)
PIN_PREFIX_2_TO_STATE: dict[str, str] = {
    "11": "Delhi",
    "12": "Haryana",
    "13": "Haryana",
    "14": "Punjab",
    "15": "Punjab",
    "16": "Punjab",
    "17": "Himachal Pradesh",
    "18": "Jammu and Kashmir",
    "19": "Jammu and Kashmir",
    "20": "Uttar Pradesh",
    "21": "Uttar Pradesh",
    "22": "Uttar Pradesh",
    "23": "Uttar Pradesh",
    "24": "Uttar Pradesh",
    "25": "Uttar Pradesh",
    "26": "Uttar Pradesh",
    "27": "Uttar Pradesh",
    "28": "Uttar Pradesh",
    "30": "Rajasthan",
    "31": "Rajasthan",
    "32": "Rajasthan",
    "33": "Rajasthan",
    "34": "Rajasthan",
    "36": "Gujarat",
    "37": "Gujarat",
    "38": "Gujarat",
    "39": "Gujarat",
    "40": "Maharashtra",
    "41": "Maharashtra",
    "42": "Maharashtra",
    "43": "Maharashtra",
    "44": "Maharashtra",
    "45": "Madhya Pradesh",
    "46": "Madhya Pradesh",
    "47": "Madhya Pradesh",
    "48": "Madhya Pradesh",
    "49": "Chhattisgarh",
    "50": "Telangana",
    "51": "Andhra Pradesh",
    "52": "Andhra Pradesh",
    "53": "Andhra Pradesh",
    "56": "Karnataka",
    "57": "Karnataka",
    "58": "Karnataka",
    "59": "Karnataka",
    "60": "Tamil Nadu",
    "61": "Tamil Nadu",
    "62": "Tamil Nadu",
    "63": "Tamil Nadu",
    "64": "Tamil Nadu",
    "67": "Kerala",
    "68": "Kerala",
    "69": "Kerala",
    "70": "West Bengal",
    "71": "West Bengal",
    "72": "West Bengal",
    "73": "West Bengal",
    "74": "West Bengal",
    "75": "Odisha",
    "76": "Odisha",
    "77": "Odisha",
    "78": "Assam",
    "80": "Bihar",
    "81": "Bihar",
    "82": "Bihar",
    "83": "Jharkhand",
    "84": "Bihar",
    "85": "Bihar",
}


def classify_state_from_pin(pin_code: str | None) -> str | None:
    """Classify canonical Indian State/UT name from an India Post 6-digit PIN code.

    Precedence: exact 6-digit UT override > 3-digit split-circle override > 2-digit prefix.
    Returns None for invalid or Army Postal Service (90-99) PINs.
    """
    pin = extract_pin_code(pin_code)
    if not pin:
        return None
    if pin in PIN_EXACT_TO_STATE:
        return PIN_EXACT_TO_STATE[pin]
    p3 = pin[:3]
    if p3 in PIN_PREFIX_3_TO_STATE:
        return PIN_PREFIX_3_TO_STATE[p3]
    p2 = pin[:2]
    return PIN_PREFIX_2_TO_STATE.get(p2)

# Common Hyderabad localities for fallback extraction ONLY when explicitly present in address text
KNOWN_LOCALITIES_BY_CITY: dict[str, tuple[str, ...]] = {
    "hyderabad": (
        "Kokapet",
        "Gachibowli",
        "Financial District",
        "Nanakramguda",
        "Narsingi",
        "Manikonda",
        "Madhapur",
        "Hitech City",
        "HITEC City",
        "Hi-Tech City",
        "Kondapur",
        "Jubilee Hills",
        "Banjara Hills",
        "Kukatpally",
        "KPHB",
        "Miyapur",
        "Begumpet",
        "Somajiguda",
        "Punjagutta",
        "Ameerpet",
        "Secunderabad",
        "Abids",
        "Koti",
        "Himayatnagar",
        "Himayat Nagar",
        "Basheerbagh",
        "Tolichowki",
        "Mehdipatnam",
        "Attapur",
        "Rajendranagar",
        "LB Nagar",
        "Dilsukhnagar",
        "Uppal",
        "Habsiguda",
        "Tarnaka",
        "Nacharam",
        "Sainikpuri",
        "Kompally",
        "Chandanagar",
        "Serilingampally",
        "Tellapur",
        "Bachupally",
        "Pragathi Nagar",
        "Nizampet",
        "BHEL",
        "Patancheru",
        "Shamshabad",
        "Masab Tank",
        "Srinagar Colony",
        "Filmnagar",
        "Film Nagar",
        "Kavuri Hills",
        "Shaikpet",
        "Raidurg",
        "Hafeezpet",
        "Alwal",
        "Bowenpally",
        "Malkajgiri",
        "AS Rao Nagar",
        "ECIL",
        "Vanasthalipuram",
        "Kothapet",
        "Malakpet",
        "Narayanguda",
        "Chikkadpally",
        "RTC X Roads",
        "Nallagandla",
        "Gopanpally",
        "Puppalaguda",
        "Khajaguda",
        "Moti Nagar",
        "Sanath Nagar",
        "Moosapet",
        "Kachiguda",
        "Balanagar",
        "Suchitra",
    ),
}

_PIN_RE = re.compile(r"\b([1-9]\d{5})\b")
_NON_ALNUM_RE = re.compile(r"[^a-z0-9\s]+")
_MULTI_SPACE_RE = re.compile(r"\s+")
_PHONE_SPLIT_RE = re.compile(r"[;,/|]+")
_EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$")


def normalize_indian_phone(raw: str | None) -> str | None:
    """Normalize an Indian business mobile or landline string to +91 format.

    Returns None for invalid/placeholder values — never guesses missing digits.
    """
    if not raw:
        return None

    for candidate in _PHONE_SPLIT_RE.split(str(raw)):
        digits = re.sub(r"\D+", "", candidate)
        if not digits:
            continue

        # 10-digit Indian mobile starting with 6-9
        if len(digits) == 10 and digits[0] in "6789":
            return f"+91{digits}"

        # Leading 0 + 10-digit mobile (e.g., 09848012345) or 0 + STD + landline (04023456789)
        if len(digits) == 11 and digits.startswith("0"):
            rest = digits[1:]
            if rest[0] in "6789":
                return f"+91{rest}"
            # Indian STD landline (e.g. 040-23456789 -> 11 digits with leading 0)
            if rest[0] in "1234578":
                return f"+91{rest}"

        # Leading 91 country code (e.g., +91 98480 12345 -> 12 digits)
        if len(digits) == 12 and digits.startswith("91"):
            rest = digits[2:]
            if rest[0] in "123456789":
                return f"+91{rest}"

        # Leading 0091 international dialing prefix
        if len(digits) == 14 and digits.startswith("0091"):
            rest = digits[4:]
            if rest[0] in "123456789":
                return f"+91{rest}"

        # 10-digit Indian landline without leading 0 (e.g., 4023456789)
        if len(digits) == 10 and digits[0] in "12345":
            return f"+91{digits}"

        # 11-digit Indian landline with 91 + 9-digit local? Skip unsafe guesses; accept 13-digit 91+0+...
        if len(digits) == 13 and digits.startswith("910"):
            rest = digits[3:]
            if len(rest) == 10 and rest[0] in "123456789":
                return f"+91{rest}"

        # 12-digit with leading 00/0 + STD longer code (e.g., 040-12345678 already handled)
        # Accept valid 10-12 digit Indian E.164 starting with +91 only if original started with +91
        if candidate.strip().startswith("+91") and 11 <= len(digits) <= 13:
            return f"+{digits}"

    return None


def extract_first_valid_phone(phones: list[str]) -> str | None:
    for p in phones:
        normalized = normalize_indian_phone(p)
        if normalized:
            return normalized
    return None


def extract_whatsapp_from_urls(urls: list[str]) -> tuple[str | None, str | None]:
    """Extract (phone_e164, matched_url) strictly from wa.me or api.whatsapp.com URLs."""
    for raw_url in urls:
        if not raw_url:
            continue
        url = str(raw_url).strip()
        candidate = url if "://" in url else f"https://{url}"
        try:
            parsed = urlparse(candidate)
        except ValueError:
            continue

        host = (parsed.netloc or "").lower().removeprefix("www.")
        phone_raw: str | None = None

        if host == "wa.me":
            path_part = parsed.path.strip("/").split("/")[0]
            if path_part.isdigit():
                phone_raw = path_part
        elif host in ("api.whatsapp.com", "web.whatsapp.com"):
            qs = parse_qs(parsed.query)
            if "phone" in qs and qs["phone"]:
                phone_raw = qs["phone"][0]

        if phone_raw:
            normalized = normalize_indian_phone(phone_raw)
            if normalized:
                return normalized, url
    return None, None


def normalize_website(url: str | None) -> tuple[str | None, str | None]:
    """Return (clean_url, normalized_domain) stripping 'www.', or (None, None)."""
    if not url:
        return None, None

    raw = str(url).strip()
    if not raw or " " in raw:
        return None, None

    if not raw.lower().startswith(("http://", "https://")):
        raw = f"https://{raw}"

    try:
        parsed = urlparse(raw)
    except ValueError:
        return None, None

    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return None, None

    host = parsed.netloc.lower().split(":")[0].removeprefix("www.")
    if "." not in host or host.startswith(".") or host.endswith("."):
        return None, None

    # Clean redundant trailing slash only when path is empty
    clean_url = raw.rstrip("/") if parsed.path in ("", "/") and not parsed.query else raw
    return clean_url, host


def is_aggregator_domain(domain: str | None) -> bool:
    if not domain:
        return False
    d = domain.lower().removeprefix("www.")
    if d in AGGREGATOR_DOMAINS:
        return True
    return any(d.endswith(f".{agg}") for agg in AGGREGATOR_DOMAINS)


def normalize_email(email: str | None) -> str | None:
    if not email:
        return None
    for part in _PHONE_SPLIT_RE.split(str(email)):
        cleaned = part.strip().lower().removeprefix("mailto:")
        if _EMAIL_RE.match(cleaned):
            return cleaned
    return None


def normalize_name(name: str | None) -> str:
    """Lowercase ASCII-friendly normalized name for deduplication & suppression."""
    if not name:
        return ""
    s = str(name).lower().replace("&", " and ")
    s = _NON_ALNUM_RE.sub(" ", s)
    s = _MULTI_SPACE_RE.sub(" ", s).strip()
    return s


def extract_pin_code(postcode: str | None, address: str | None = None) -> str | None:
    """Extract a valid 6-digit Indian PIN code (first digit 1-9)."""
    for value in (postcode, address):
        if not value:
            continue
        match = _PIN_RE.search(str(value))
        if match:
            return match.group(1)
    return None


def extract_locality(
    locality: str | None,
    address: str | None,
    city: str,
    pin_code: str | None = None,
) -> str | None:
    """Resolve sub-locality in priority order without inventing values:

    1. Explicit `locality` distinct from `city`
    2. Known neighborhood name present in `address`
    3. Official PIN-code-to-locality fallback map (`PIN_CODE_TO_LOCALITY`)
    """
    city_norm = normalize_name(city)

    if locality:
        loc_clean = str(locality).strip()
        if loc_clean and normalize_name(loc_clean) != city_norm:
            return loc_clean

    if address:
        addr_lower = address.lower()
        known = KNOWN_LOCALITIES_BY_CITY.get(city_norm, ())
        for area in known:
            if re.search(rf"\b{re.escape(area.lower())}\b", addr_lower):
                return area

    effective_pin = extract_pin_code(pin_code, address)
    if effective_pin and effective_pin in PIN_CODE_TO_LOCALITY:
        return PIN_CODE_TO_LOCALITY[effective_pin]

    return None


def haversine_meters(
    lat1: float | None,
    lon1: float | None,
    lat2: float | None,
    lon2: float | None,
) -> float | None:
    """Great-circle distance between two WGS84 points in meters."""
    if None in (lat1, lon1, lat2, lon2):
        return None
    assert lat1 is not None and lon1 is not None and lat2 is not None and lon2 is not None
    r = 6_371_000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    )
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def make_name_city_key(name: str | None, city: str | None) -> str:
    return f"{normalize_name(name)}|{normalize_name(city)}"
