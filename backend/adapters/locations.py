from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, field_validator

# Bounding box covering all of India (WGS84: min_lon, min_lat, max_lon, max_lat)
INDIA_BBOX: tuple[float, float, float, float] = (68.1, 6.5, 97.4, 37.1)


class StateConfig(BaseModel):
    """Configuration for an Indian State or Union Territory."""

    slug: str
    name: str
    iso_code: str
    is_ut: bool = False
    aliases: tuple[str, ...] = ()
    bbox: tuple[float, float, float, float]


# All 28 Indian States + 8 Union Territories (36 total)
INDIA_STATES_AND_UTS: dict[str, StateConfig] = {
    # --- 28 States ---
    "andhra_pradesh": StateConfig(
        slug="andhra_pradesh", name="Andhra Pradesh", iso_code="AP",
        aliases=("ap", "andhra"), bbox=(76.75, 12.62, 84.76, 19.16),
    ),
    "arunachal_pradesh": StateConfig(
        slug="arunachal_pradesh", name="Arunachal Pradesh", iso_code="AR",
        aliases=("arunachal",), bbox=(91.55, 26.64, 97.40, 29.46),
    ),
    "assam": StateConfig(
        slug="assam", name="Assam", iso_code="AS",
        aliases=(), bbox=(89.68, 24.13, 96.01, 27.97),
    ),
    "bihar": StateConfig(
        slug="bihar", name="Bihar", iso_code="BR",
        aliases=(), bbox=(83.31, 24.28, 88.29, 27.52),
    ),
    "chhattisgarh": StateConfig(
        slug="chhattisgarh", name="Chhattisgarh", iso_code="CT",
        aliases=("chattisgarh", "cg"), bbox=(80.24, 17.78, 84.39, 24.12),
    ),
    "goa": StateConfig(
        slug="goa", name="Goa", iso_code="GA",
        aliases=(), bbox=(73.67, 14.89, 74.34, 15.80),
    ),
    "gujarat": StateConfig(
        slug="gujarat", name="Gujarat", iso_code="GJ",
        aliases=("gj",), bbox=(68.16, 20.11, 74.48, 24.71),
    ),
    "haryana": StateConfig(
        slug="haryana", name="Haryana", iso_code="HR",
        aliases=("hr",), bbox=(74.46, 27.65, 77.60, 30.92),
    ),
    "himachal_pradesh": StateConfig(
        slug="himachal_pradesh", name="Himachal Pradesh", iso_code="HP",
        aliases=("himachal", "hp"), bbox=(75.59, 30.38, 79.00, 33.25),
    ),
    "jharkhand": StateConfig(
        slug="jharkhand", name="Jharkhand", iso_code="JH",
        aliases=("jh",), bbox=(83.32, 21.97, 87.96, 25.35),
    ),
    "karnataka": StateConfig(
        slug="karnataka", name="Karnataka", iso_code="KA",
        aliases=("ka",), bbox=(74.05, 11.59, 78.59, 18.47),
    ),
    "kerala": StateConfig(
        slug="kerala", name="Kerala", iso_code="KL",
        aliases=("kl",), bbox=(74.86, 8.29, 77.41, 12.79),
    ),
    "madhya_pradesh": StateConfig(
        slug="madhya_pradesh", name="Madhya Pradesh", iso_code="MP",
        aliases=("mp",), bbox=(74.03, 21.08, 82.81, 26.87),
    ),
    "maharashtra": StateConfig(
        slug="maharashtra", name="Maharashtra", iso_code="MH",
        aliases=("mh",), bbox=(72.64, 15.60, 80.90, 22.03),
    ),
    "manipur": StateConfig(
        slug="manipur", name="Manipur", iso_code="MN",
        aliases=(), bbox=(92.97, 23.83, 94.78, 25.68),
    ),
    "meghalaya": StateConfig(
        slug="meghalaya", name="Meghalaya", iso_code="ML",
        aliases=(), bbox=(89.81, 25.03, 92.80, 26.12),
    ),
    "mizoram": StateConfig(
        slug="mizoram", name="Mizoram", iso_code="MZ",
        aliases=(), bbox=(92.26, 21.94, 93.44, 24.52),
    ),
    "nagaland": StateConfig(
        slug="nagaland", name="Nagaland", iso_code="NL",
        aliases=(), bbox=(93.33, 25.19, 95.24, 27.04),
    ),
    "odisha": StateConfig(
        slug="odisha", name="Odisha", iso_code="OR",
        aliases=("orissa",), bbox=(81.38, 17.78, 87.49, 22.57),
    ),
    "punjab": StateConfig(
        slug="punjab", name="Punjab", iso_code="PB",
        aliases=("pb",), bbox=(73.88, 29.54, 76.94, 32.51),
    ),
    "rajasthan": StateConfig(
        slug="rajasthan", name="Rajasthan", iso_code="RJ",
        aliases=("rj",), bbox=(69.49, 23.06, 78.26, 30.20),
    ),
    "sikkim": StateConfig(
        slug="sikkim", name="Sikkim", iso_code="SK",
        aliases=(), bbox=(88.01, 27.07, 88.92, 28.13),
    ),
    "tamil_nadu": StateConfig(
        slug="tamil_nadu", name="Tamil Nadu", iso_code="TN",
        aliases=("tamilnadu", "tn"), bbox=(76.23, 8.07, 80.35, 13.56),
    ),
    "telangana": StateConfig(
        slug="telangana", name="Telangana", iso_code="TG",
        aliases=("ts", "tg"), bbox=(77.23, 15.83, 81.32, 19.91),
    ),
    "tripura": StateConfig(
        slug="tripura", name="Tripura", iso_code="TR",
        aliases=(), bbox=(91.15, 22.94, 92.34, 24.53),
    ),
    "uttar_pradesh": StateConfig(
        slug="uttar_pradesh", name="Uttar Pradesh", iso_code="UP",
        aliases=("up",), bbox=(77.08, 23.87, 84.63, 30.41),
    ),
    "uttarakhand": StateConfig(
        slug="uttarakhand", name="Uttarakhand", iso_code="UT",
        aliases=("uttaranchal", "uk"), bbox=(77.57, 28.72, 81.04, 31.46),
    ),
    "west_bengal": StateConfig(
        slug="west_bengal", name="West Bengal", iso_code="WB",
        aliases=("wb", "bengal"), bbox=(85.82, 21.52, 89.88, 27.22),
    ),
    # --- 8 Union Territories ---
    "andaman_and_nicobar_islands": StateConfig(
        slug="andaman_and_nicobar_islands", name="Andaman and Nicobar Islands", iso_code="AN",
        is_ut=True, aliases=("andaman and nicobar", "andaman & nicobar", "andaman", "nicobar"),
        bbox=(92.20, 6.75, 93.95, 13.68),
    ),
    "chandigarh": StateConfig(
        slug="chandigarh", name="Chandigarh", iso_code="CH",
        is_ut=True, aliases=(), bbox=(76.69, 30.67, 76.85, 30.80),
    ),
    "dadra_and_nagar_haveli_and_daman_and_diu": StateConfig(
        slug="dadra_and_nagar_haveli_and_daman_and_diu",
        name="Dadra and Nagar Haveli and Daman and Diu", iso_code="DN",
        is_ut=True, aliases=("daman and diu", "dadra and nagar haveli", "daman & diu", "dnhdd"),
        bbox=(70.86, 20.08, 73.22, 20.76),
    ),
    "delhi": StateConfig(
        slug="delhi", name="Delhi", iso_code="DL",
        is_ut=True, aliases=("nct of delhi", "national capital territory of delhi", "delhi ncr", "dl"),
        bbox=(76.84, 28.40, 77.35, 28.88),
    ),
    "jammu_and_kashmir": StateConfig(
        slug="jammu_and_kashmir", name="Jammu and Kashmir", iso_code="JK",
        is_ut=True, aliases=("jammu & kashmir", "j&k", "jk", "kashmir"),
        bbox=(73.75, 32.28, 76.85, 35.15),
    ),
    "ladakh": StateConfig(
        slug="ladakh", name="Ladakh", iso_code="LA",
        is_ut=True, aliases=("leh ladakh",), bbox=(75.50, 32.25, 79.95, 35.80),
    ),
    "lakshadweep": StateConfig(
        slug="lakshadweep", name="Lakshadweep", iso_code="LD",
        is_ut=True, aliases=(), bbox=(71.68, 8.26, 74.02, 12.28),
    ),
    "puducherry": StateConfig(
        slug="puducherry", name="Puducherry", iso_code="PY",
        is_ut=True, aliases=("pondicherry",), bbox=(79.72, 11.83, 79.92, 12.06),
    ),
}

ALL_INDIAN_STATE_NAMES: list[str] = sorted(s.name for s in INDIA_STATES_AND_UTS.values())

_STATE_LOOKUP: dict[str, StateConfig] = {}
for _st in INDIA_STATES_AND_UTS.values():
    _STATE_LOOKUP[_st.name.lower()] = _st
    _STATE_LOOKUP[_st.slug] = _st
    _STATE_LOOKUP[_st.slug.replace("_", " ")] = _st
    _STATE_LOOKUP[_st.iso_code.lower()] = _st
    _STATE_LOOKUP[f"in-{_st.iso_code.lower()}"] = _st
    for _alias in _st.aliases:
        _STATE_LOOKUP[_alias.lower()] = _st
# Common alternate ISO code for Telangana (TS vs TG)
_STATE_LOOKUP["in-ts"] = INDIA_STATES_AND_UTS["telangana"]
_STATE_LOOKUP["in-od"] = INDIA_STATES_AND_UTS["odisha"]
_STATE_LOOKUP["in-uk"] = INDIA_STATES_AND_UTS["uttarakhand"]
_STATE_LOOKUP["in-cg"] = INDIA_STATES_AND_UTS["chhattisgarh"]


def resolve_state(raw: str | None) -> StateConfig | None:
    """Resolve an Indian State/UT name, alias, or ISO code (e.g. 'MP', 'IN-MP', 'Madhya Pradesh')."""
    if not raw:
        return None
    key = raw.strip().lower().replace("&", "and")
    if key in _STATE_LOOKUP:
        return _STATE_LOOKUP[key]
    raw_lower = raw.strip().lower()
    if raw_lower in _STATE_LOOKUP:
        return _STATE_LOOKUP[raw_lower]
    key_collapsed = " ".join(key.split())
    return _STATE_LOOKUP.get(key_collapsed)


class RegionConfig(BaseModel):
    """Configurable Indian geographic region defined by bounding box.

    bbox format: (min_lon, min_lat, max_lon, max_lat) — WGS84 (EPSG:4326).
    """

    slug: str
    city: str | None = None
    state: str | None = None
    locality: str | None = None
    region_scope: Literal["locality", "city", "state", "country"] = "city"
    state_iso_code: str | None = None
    bbox: tuple[float, float, float, float]

    @field_validator("bbox")
    @classmethod
    def validate_bbox(
        cls, value: tuple[float, float, float, float]
    ) -> tuple[float, float, float, float]:
        min_lon, min_lat, max_lon, max_lat = value
        if not (-180 <= min_lon < max_lon <= 180 and -90 <= min_lat < max_lat <= 90):
            raise ValueError(f"Invalid bbox coordinates: {value}")
        return value

    @property
    def overpass_bbox(self) -> tuple[float, float, float, float]:
        """Overpass API expects (south, west, north, east) = (min_lat, min_lon, max_lat, max_lon)."""
        min_lon, min_lat, max_lon, max_lat = self.bbox
        return (min_lat, min_lon, max_lat, max_lon)

    @property
    def display_label(self) -> str:
        if self.region_scope == "country":
            return "All India"
        if self.region_scope == "state":
            return self.state or self.slug
        if self.locality and self.city:
            return f"{self.locality}, {self.city}"
        if self.city and self.state:
            return f"{self.city}, {self.state}"
        return self.city or self.state or self.slug


# 55+ Top Indian Cities & Localities
REGION_PRESETS: dict[str, RegionConfig] = {
    # Telangana
    "hyderabad": RegionConfig(slug="hyderabad", city="Hyderabad", state="Telangana", state_iso_code="TG", bbox=(78.20, 17.20, 78.65, 17.60)),
    "kokapet": RegionConfig(slug="kokapet", city="Hyderabad", state="Telangana", locality="Kokapet", region_scope="locality", state_iso_code="TG", bbox=(78.31, 17.37, 78.36, 17.42)),
    "warangal": RegionConfig(slug="warangal", city="Warangal", state="Telangana", state_iso_code="TG", bbox=(79.48, 17.90, 79.68, 18.06)),
    "nizamabad": RegionConfig(slug="nizamabad", city="Nizamabad", state="Telangana", state_iso_code="TG", bbox=(78.02, 18.62, 78.18, 18.74)),
    "karimnagar": RegionConfig(slug="karimnagar", city="Karimnagar", state="Telangana", state_iso_code="TG", bbox=(79.06, 18.38, 79.22, 18.50)),
    "khammam": RegionConfig(slug="khammam", city="Khammam", state="Telangana", state_iso_code="TG", bbox=(80.08, 17.18, 80.24, 17.32)),
    # Andhra Pradesh (all 8 major cities)
    "visakhapatnam": RegionConfig(slug="visakhapatnam", city="Visakhapatnam", state="Andhra Pradesh", state_iso_code="AP", bbox=(83.15, 17.62, 83.42, 17.85)),
    "vijayawada": RegionConfig(slug="vijayawada", city="Vijayawada", state="Andhra Pradesh", state_iso_code="AP", bbox=(80.54, 16.44, 80.74, 16.58)),
    "guntur": RegionConfig(slug="guntur", city="Guntur", state="Andhra Pradesh", state_iso_code="AP", bbox=(80.37, 16.24, 80.51, 16.37)),
    "tirupati": RegionConfig(slug="tirupati", city="Tirupati", state="Andhra Pradesh", state_iso_code="AP", bbox=(79.35, 13.58, 79.50, 13.69)),
    "nellore": RegionConfig(slug="nellore", city="Nellore", state="Andhra Pradesh", state_iso_code="AP", bbox=(79.92, 14.38, 80.06, 14.50)),
    "rajahmundry": RegionConfig(slug="rajahmundry", city="Rajahmundry", state="Andhra Pradesh", state_iso_code="AP", bbox=(81.72, 16.95, 81.85, 17.06)),
    "kakinada": RegionConfig(slug="kakinada", city="Kakinada", state="Andhra Pradesh", state_iso_code="AP", bbox=(82.18, 16.91, 82.30, 17.03)),
    "kurnool": RegionConfig(slug="kurnool", city="Kurnool", state="Andhra Pradesh", state_iso_code="AP", bbox=(77.98, 15.77, 78.10, 15.88)),
    # Karnataka
    "bengaluru": RegionConfig(slug="bengaluru", city="Bengaluru", state="Karnataka", state_iso_code="KA", bbox=(77.46, 12.83, 77.78, 13.14)),
    "mysuru": RegionConfig(slug="mysuru", city="Mysuru", state="Karnataka", state_iso_code="KA", bbox=(76.55, 12.22, 76.74, 12.39)),
    "mangaluru": RegionConfig(slug="mangaluru", city="Mangaluru", state="Karnataka", state_iso_code="KA", bbox=(74.78, 12.80, 74.94, 12.98)),
    "hubballi": RegionConfig(slug="hubballi", city="Hubballi", state="Karnataka", state_iso_code="KA", bbox=(75.04, 15.29, 75.22, 15.42)),
    # Tamil Nadu
    "chennai": RegionConfig(slug="chennai", city="Chennai", state="Tamil Nadu", state_iso_code="TN", bbox=(80.12, 12.88, 80.33, 13.20)),
    "coimbatore": RegionConfig(slug="coimbatore", city="Coimbatore", state="Tamil Nadu", state_iso_code="TN", bbox=(76.87, 10.92, 77.08, 11.12)),
    "madurai": RegionConfig(slug="madurai", city="Madurai", state="Tamil Nadu", state_iso_code="TN", bbox=(78.04, 9.85, 78.22, 10.02)),
    "tiruchirappalli": RegionConfig(slug="tiruchirappalli", city="Tiruchirappalli", state="Tamil Nadu", state_iso_code="TN", bbox=(78.60, 10.72, 78.79, 10.89)),
    "salem": RegionConfig(slug="salem", city="Salem", state="Tamil Nadu", state_iso_code="TN", bbox=(78.08, 11.59, 78.23, 11.73)),
    # Kerala
    "kochi": RegionConfig(slug="kochi", city="Kochi", state="Kerala", state_iso_code="KL", bbox=(76.20, 9.89, 76.42, 10.10)),
    "thiruvananthapuram": RegionConfig(slug="thiruvananthapuram", city="Thiruvananthapuram", state="Kerala", state_iso_code="KL", bbox=(76.86, 8.42, 77.04, 8.59)),
    "kozhikode": RegionConfig(slug="kozhikode", city="Kozhikode", state="Kerala", state_iso_code="KL", bbox=(75.72, 11.18, 75.86, 11.34)),
    # Maharashtra
    "mumbai": RegionConfig(slug="mumbai", city="Mumbai", state="Maharashtra", state_iso_code="MH", bbox=(72.77, 18.89, 72.99, 19.27)),
    "pune": RegionConfig(slug="pune", city="Pune", state="Maharashtra", state_iso_code="MH", bbox=(73.73, 18.42, 74.02, 18.65)),
    "nagpur": RegionConfig(slug="nagpur", city="Nagpur", state="Maharashtra", state_iso_code="MH", bbox=(78.98, 21.05, 79.22, 21.24)),
    "nashik": RegionConfig(slug="nashik", city="Nashik", state="Maharashtra", state_iso_code="MH", bbox=(73.70, 19.92, 73.88, 20.08)),
    "thane": RegionConfig(slug="thane", city="Thane", state="Maharashtra", state_iso_code="MH", bbox=(72.92, 19.15, 73.08, 19.30)),
    "navi_mumbai": RegionConfig(slug="navi_mumbai", city="Navi Mumbai", state="Maharashtra", state_iso_code="MH", bbox=(72.98, 18.96, 73.12, 19.16)),
    "aurangabad": RegionConfig(slug="aurangabad", city="Chhatrapati Sambhajinagar", state="Maharashtra", state_iso_code="MH", bbox=(75.25, 19.82, 75.44, 19.96)),
    # Gujarat
    "ahmedabad": RegionConfig(slug="ahmedabad", city="Ahmedabad", state="Gujarat", state_iso_code="GJ", bbox=(72.46, 22.92, 72.72, 23.16)),
    "surat": RegionConfig(slug="surat", city="Surat", state="Gujarat", state_iso_code="GJ", bbox=(72.72, 21.09, 72.94, 21.27)),
    "vadodara": RegionConfig(slug="vadodara", city="Vadodara", state="Gujarat", state_iso_code="GJ", bbox=(73.10, 22.22, 73.28, 22.38)),
    "rajkot": RegionConfig(slug="rajkot", city="Rajkot", state="Gujarat", state_iso_code="GJ", bbox=(70.72, 22.22, 70.88, 22.38)),
    # Madhya Pradesh
    "indore": RegionConfig(slug="indore", city="Indore", state="Madhya Pradesh", state_iso_code="MP", bbox=(75.76, 22.63, 75.98, 22.82)),
    "bhopal": RegionConfig(slug="bhopal", city="Bhopal", state="Madhya Pradesh", state_iso_code="MP", bbox=(77.31, 23.15, 77.54, 23.35)),
    "jabalpur": RegionConfig(slug="jabalpur", city="Jabalpur", state="Madhya Pradesh", state_iso_code="MP", bbox=(79.85, 23.09, 80.04, 23.25)),
    "gwalior": RegionConfig(slug="gwalior", city="Gwalior", state="Madhya Pradesh", state_iso_code="MP", bbox=(78.10, 26.14, 78.28, 26.30)),
    "ujjain": RegionConfig(slug="ujjain", city="Ujjain", state="Madhya Pradesh", state_iso_code="MP", bbox=(75.72, 23.12, 75.86, 23.24)),
    # Rajasthan
    "jaipur": RegionConfig(slug="jaipur", city="Jaipur", state="Rajasthan", state_iso_code="RJ", bbox=(75.68, 26.78, 75.95, 27.02)),
    "jodhpur": RegionConfig(slug="jodhpur", city="Jodhpur", state="Rajasthan", state_iso_code="RJ", bbox=(72.94, 26.20, 73.12, 26.36)),
    "udaipur": RegionConfig(slug="udaipur", city="Udaipur", state="Rajasthan", state_iso_code="RJ", bbox=(73.62, 24.51, 73.79, 24.66)),
    "kota": RegionConfig(slug="kota", city="Kota", state="Rajasthan", state_iso_code="RJ", bbox=(75.78, 25.10, 75.94, 25.25)),
    # Delhi / NCR
    "delhi": RegionConfig(slug="delhi", city="Delhi", state="Delhi", state_iso_code="DL", bbox=(76.84, 28.40, 77.35, 28.88)),
    "new_delhi": RegionConfig(slug="new_delhi", city="New Delhi", state="Delhi", state_iso_code="DL", bbox=(77.12, 28.52, 77.30, 28.68)),
    "gurugram": RegionConfig(slug="gurugram", city="Gurugram", state="Haryana", state_iso_code="HR", bbox=(76.93, 28.36, 77.16, 28.54)),
    "faridabad": RegionConfig(slug="faridabad", city="Faridabad", state="Haryana", state_iso_code="HR", bbox=(77.24, 28.32, 77.41, 28.49)),
    "noida": RegionConfig(slug="noida", city="Noida", state="Uttar Pradesh", state_iso_code="UP", bbox=(77.29, 28.46, 77.48, 28.65)),
    "ghaziabad": RegionConfig(slug="ghaziabad", city="Ghaziabad", state="Uttar Pradesh", state_iso_code="UP", bbox=(77.32, 28.60, 77.52, 28.74)),
    # Uttar Pradesh
    "lucknow": RegionConfig(slug="lucknow", city="Lucknow", state="Uttar Pradesh", state_iso_code="UP", bbox=(80.82, 26.75, 81.08, 26.96)),
    "kanpur": RegionConfig(slug="kanpur", city="Kanpur", state="Uttar Pradesh", state_iso_code="UP", bbox=(80.22, 26.36, 80.44, 26.55)),
    "varanasi": RegionConfig(slug="varanasi", city="Varanasi", state="Uttar Pradesh", state_iso_code="UP", bbox=(82.90, 25.23, 83.09, 25.39)),
    "agra": RegionConfig(slug="agra", city="Agra", state="Uttar Pradesh", state_iso_code="UP", bbox=(77.93, 27.10, 78.10, 27.25)),
    "prayagraj": RegionConfig(slug="prayagraj", city="Prayagraj", state="Uttar Pradesh", state_iso_code="UP", bbox=(81.76, 25.37, 81.94, 25.52)),
    "meerut": RegionConfig(slug="meerut", city="Meerut", state="Uttar Pradesh", state_iso_code="UP", bbox=(77.62, 28.92, 77.79, 29.07)),
    # Punjab & Chandigarh
    "chandigarh": RegionConfig(slug="chandigarh", city="Chandigarh", state="Chandigarh", state_iso_code="CH", bbox=(76.69, 30.67, 76.85, 30.80)),
    "ludhiana": RegionConfig(slug="ludhiana", city="Ludhiana", state="Punjab", state_iso_code="PB", bbox=(75.76, 30.83, 75.95, 30.98)),
    "amritsar": RegionConfig(slug="amritsar", city="Amritsar", state="Punjab", state_iso_code="PB", bbox=(74.79, 31.56, 74.96, 31.71)),
    # East & North-East
    "kolkata": RegionConfig(slug="kolkata", city="Kolkata", state="West Bengal", state_iso_code="WB", bbox=(88.24, 22.43, 88.49, 22.68)),
    "siliguri": RegionConfig(slug="siliguri", city="Siliguri", state="West Bengal", state_iso_code="WB", bbox=(88.34, 26.64, 88.50, 26.79)),
    "bhubaneswar": RegionConfig(slug="bhubaneswar", city="Bhubaneswar", state="Odisha", state_iso_code="OR", bbox=(85.74, 20.19, 85.92, 20.38)),
    "cuttack": RegionConfig(slug="cuttack", city="Cuttack", state="Odisha", state_iso_code="OR", bbox=(85.79, 20.41, 85.95, 20.53)),
    "patna": RegionConfig(slug="patna", city="Patna", state="Bihar", state_iso_code="BR", bbox=(85.03, 25.54, 85.26, 25.67)),
    "ranchi": RegionConfig(slug="ranchi", city="Ranchi", state="Jharkhand", state_iso_code="JH", bbox=(85.24, 23.27, 85.42, 23.43)),
    "guwahati": RegionConfig(slug="guwahati", city="Guwahati", state="Assam", state_iso_code="AS", bbox=(91.64, 26.10, 91.86, 26.25)),
    # Central, Hill & UT Cities
    "raipur": RegionConfig(slug="raipur", city="Raipur", state="Chhattisgarh", state_iso_code="CT", bbox=(81.55, 21.17, 81.74, 21.33)),
    "dehradun": RegionConfig(slug="dehradun", city="Dehradun", state="Uttarakhand", state_iso_code="UT", bbox=(77.95, 30.25, 78.12, 30.40)),
    "shimla": RegionConfig(slug="shimla", city="Shimla", state="Himachal Pradesh", state_iso_code="HP", bbox=(77.09, 31.04, 77.24, 31.16)),
    "panaji": RegionConfig(slug="panaji", city="Panaji", state="Goa", state_iso_code="GA", bbox=(73.78, 15.44, 73.90, 15.54)),
    "srinagar": RegionConfig(slug="srinagar", city="Srinagar", state="Jammu and Kashmir", state_iso_code="JK", bbox=(74.71, 34.00, 74.91, 34.18)),
    "puducherry": RegionConfig(slug="puducherry", city="Puducherry", state="Puducherry", state_iso_code="PY", bbox=(79.76, 11.88, 79.88, 11.99)),
}

# Common alternate city spellings
CITY_ALIASES: dict[str, str] = {
    "bangalore": "bengaluru",
    "vizag": "visakhapatnam",
    "rajamahendravaram": "rajahmundry",
    "trivandrum": "thiruvananthapuram",
    "calicut": "kozhikode",
    "cochin": "kochi",
    "mysore": "mysuru",
    "mangalore": "mangaluru",
    "hubli": "hubballi",
    "trichy": "tiruchirappalli",
    "gurgaon": "gurugram",
    "allahabad": "prayagraj",
    "pondicherry": "puducherry",
    "calcutta": "kolkata",
    "bombay": "mumbai",
    "madras": "chennai",
    "poona": "pune",
    "baroda": "vadodara",
    "banaras": "varanasi",
    "benares": "varanasi",
    "chhatrapati sambhajinagar": "aurangabad",
    "panjim": "panaji",
}


@dataclass(frozen=True)
class CategoryDefinition:
    canonical: str
    display_name: str
    overture_terms: tuple[str, ...]
    osm_selectors: tuple[tuple[str, str], ...]


CATEGORY_DEFINITIONS: dict[str, CategoryDefinition] = {
    "cafe": CategoryDefinition(
        canonical="cafe",
        display_name="Cafe",
        overture_terms=(
            "cafe",
            "coffee_shop",
            "tea_room",
            "tea_house",
            "bakery",
            "patisserie",
            "dessert_shop",
            "juice_bar",
            "bistro",
            "bubble_tea",
            "bubble_tea_shop",
            "snack_bar",
            "espresso_bar",
            "bakery_cafe",
            "internet_cafe",
            "coffee_roastery",
            "ice_cream_shop",
            "sweet_shop",
            "cake_shop",
            "pastry_shop",
            "confectionery",
            "smoothie_juice_bar",
            "chai_shop",
        ),
        osm_selectors=(
            ("amenity", "cafe"),
            ("shop", "coffee"),
            ("shop", "tea"),
            ("shop", "bakery"),
            ("shop", "pastry"),
            ("shop", "confectionery"),
            ("amenity", "ice_cream"),
            ("amenity", "juice_bar"),
        ),
    ),
    "gym": CategoryDefinition(
        canonical="gym",
        display_name="Gym",
        overture_terms=(
            "gym",
            "fitness_center",
            "fitness_centre",
            "health_club",
            "yoga_studio",
            "pilates_studio",
            "crossfit_gym",
            "boxing_gym",
            "martial_arts_club",
            "fitness_studio",
            "zumba_studio",
            "aerobics_studio",
            "sports_club",
            "athletic_club",
            "gymnastics_center",
            "personal_trainer",
            "weightlifting_gym",
            "wellness_center",
        ),
        osm_selectors=(
            ("leisure", "fitness_centre"),
            ("leisure", "sports_centre"),
            ("amenity", "gym"),
            ("sport", "fitness"),
            ("sport", "yoga"),
        ),
    ),
    "restaurant": CategoryDefinition(
        canonical="restaurant",
        display_name="Restaurant",
        overture_terms=(
            "restaurant",
            "casual_eatery",
            "fast_food_restaurant",
            "indian_restaurant",
            "south_indian_restaurant",
            "north_indian_restaurant",
            "andhra_restaurant",
            "hyderabadi_restaurant",
            "biryani_restaurant",
            "dhaba",
            "tiffin_center",
            "mess",
            "street_food",
            "takeout_restaurant",
            "asian_restaurant",
            "mughlai_restaurant",
            "tandoori_restaurant",
            "kebab_shop",
            "shawarma_shop",
            "burger_restaurant",
            "noodle_house",
            "diner",
            "pizza_restaurant",
            "chinese_restaurant",
            "vegetarian_restaurant",
            "food_court",
            "family_style_restaurant",
            "fine_dining_restaurant",
            "barbecue_restaurant",
            "seafood_restaurant",
        ),
        osm_selectors=(
            ("amenity", "restaurant"),
            ("amenity", "fast_food"),
            ("amenity", "food_court"),
        ),
    ),
    "clinic": CategoryDefinition(
        canonical="clinic",
        display_name="Clinic",
        overture_terms=(
            "clinic",
            "medical_clinic",
            "health_clinic",
            "dental_clinic",
            "dentist",
            "doctor",
            "physician",
            "hospital",
            "nursing_home",
            "maternity_clinic",
            "orthopedic_clinic",
            "ent_clinic",
            "gynecologist",
            "optometrist",
            "pathology_lab",
            "medical_lab",
            "fertility_clinic",
            "veterinary_clinic",
            "urgent_care_clinic",
            "eye_clinic",
            "skin_clinic",
            "dermatologist",
            "pediatrician",
            "physiotherapist",
            "diagnostic_center",
            "medical_center",
            "polyclinic",
            "ayurvedic_clinic",
            "homeopathic_clinic",
        ),
        osm_selectors=(
            ("amenity", "clinic"),
            ("amenity", "doctors"),
            ("amenity", "dentist"),
            ("healthcare", "clinic"),
            ("healthcare", "doctor"),
            ("healthcare", "dentist"),
            ("healthcare", "physiotherapist"),
            ("healthcare", "laboratory"),
        ),
    ),
    "salon": CategoryDefinition(
        canonical="salon",
        display_name="Salon",
        overture_terms=(
            "salon",
            "hair_salon",
            "beauty_salon",
            "barber_shop",
            "barber",
            "nail_salon",
            "spa",
            "day_spa",
            "beauty_parlor",
            "beauty_parlour",
            "unisex_salon",
            "men_salon",
            "hair_removal",
            "skincare_clinic",
            "bridal_makeup",
            "tattoo_and_piercing_shop",
            "makeup_artist",
            "massage_therapy",
        ),
        osm_selectors=(
            ("shop", "hairdresser"),
            ("shop", "beauty"),
            ("shop", "massage"),
            ("shop", "cosmetics"),
            ("amenity", "spa"),
        ),
    ),
    "hotel": CategoryDefinition(
        canonical="hotel",
        display_name="Hotel",
        overture_terms=(
            "hotel",
            "resort",
            "motel",
            "guest_house",
            "bed_and_breakfast",
            "hostel",
            "inn",
            "boutique_hotel",
            "lodge",
            "homestay",
            "dharamshala",
            "business_hotel",
            "heritage_hotel",
            "vacation_rental",
            "serviced_apartment",
            "lodging",
        ),
        osm_selectors=(
            ("tourism", "hotel"),
            ("tourism", "guest_house"),
            ("tourism", "motel"),
            ("tourism", "resort"),
            ("tourism", "hostel"),
            ("tourism", "apartment"),
        ),
    ),
}


def is_all_categories(categories: list[str] | None) -> bool:
    """Return True if ingestion should include unrestricted categories ('all')."""
    if not categories:
        return True
    norm = {c.strip().lower() for c in categories if c and c.strip()}
    return not norm or "all" in norm or "*" in norm


def resolve_region(
    city: str | None = None,
    *,
    state: str | None = None,
    locality: str | None = None,
    bbox: tuple[float, float, float, float] | None = None,
    all_india: bool = False,
) -> RegionConfig:
    """Resolve an Indian locality, city, state/UT, custom bbox, or all-India region."""
    if all_india:
        return RegionConfig(
            slug="all_india",
            city=None,
            state=None,
            locality=None,
            region_scope="country",
            bbox=INDIA_BBOX,
        )

    loc_clean = locality.strip() if locality and locality.strip() else None
    city_clean = city.strip() if city and city.strip() else None
    state_clean = state.strip() if state and state.strip() else None

    if bbox is not None:
        resolved_st = resolve_state(state_clean)
        scope: Literal["locality", "city", "state", "country"] = (
            "locality" if loc_clean else ("city" if city_clean else "state")
        )
        slug = (loc_clean or city_clean or state_clean or "custom").lower().replace(" ", "_")
        return RegionConfig(
            slug=slug,
            city=city_clean.title() if city_clean else None,
            state=resolved_st.name if resolved_st else (state_clean or "Unknown"),
            locality=loc_clean.title() if loc_clean else None,
            region_scope=scope,
            state_iso_code=resolved_st.iso_code if resolved_st else None,
            bbox=bbox,
        )

    # Check locality preset first (e.g. kokapet)
    if loc_clean:
        loc_slug = loc_clean.lower().replace(" ", "_")
        loc_slug = CITY_ALIASES.get(loc_clean.lower(), loc_slug)
        if loc_slug in REGION_PRESETS:
            return REGION_PRESETS[loc_slug]

    # Check city preset (including aliases)
    if city_clean:
        city_lower = city_clean.lower()
        city_slug = CITY_ALIASES.get(city_lower, city_lower.replace(" ", "_"))
        if city_slug in REGION_PRESETS:
            preset = REGION_PRESETS[city_slug]
            if loc_clean and preset.locality is None:
                return preset.model_copy(
                    update={"locality": loc_clean.title(), "region_scope": "locality"}
                )
            return preset
        # Maybe user typed a state name into city field
        st_from_city = resolve_state(city_clean)
        if st_from_city and not state_clean:
            return RegionConfig(
                slug=st_from_city.slug,
                city=None,
                state=st_from_city.name,
                locality=None,
                region_scope="state",
                state_iso_code=st_from_city.iso_code,
                bbox=st_from_city.bbox,
            )

    # State/UT-wide region
    if state_clean:
        resolved_st = resolve_state(state_clean)
        if resolved_st is not None:
            return RegionConfig(
                slug=resolved_st.slug,
                city=city_clean.title() if city_clean else None,
                state=resolved_st.name,
                locality=loc_clean.title() if loc_clean else None,
                region_scope="city" if city_clean else "state",
                state_iso_code=resolved_st.iso_code,
                bbox=resolved_st.bbox,
            )

    available_states = ", ".join(ALL_INDIAN_STATE_NAMES[:10]) + ", ..."
    available_cities = ", ".join(sorted(list(REGION_PRESETS.keys())[:12])) + ", ..."
    raise ValueError(
        f"Could not resolve region for city={city!r}, state={state!r}, locality={locality!r}. "
        f"Use a supported state ({available_states}), city preset ({available_cities}), "
        f"--all-india, or provide --bbox min_lon,min_lat,max_lon,max_lat."
    )


def map_overture_term_to_canonical(
    primary: str | None,
    basic: str | None = None,
    hierarchy: list[str] | None = None,
    alternates: list[str] | None = None,
    *,
    allow_unmapped: bool = False,
) -> str | None:
    """Map an Overture category/taxonomy value to a configured canonical category.

    When `allow_unmapped=True`, falls back to basic_category / primary_category.
    """
    candidates: list[str] = []
    for item in (primary, basic):
        if item:
            candidates.append(item.strip().lower())
    for seq in (alternates or [], hierarchy or []):
        for item in seq:
            if item:
                candidates.append(str(item).strip().lower())

    for cand in candidates:
        for canonical, definition in CATEGORY_DEFINITIONS.items():
            if cand in definition.overture_terms:
                return canonical

    if allow_unmapped:
        fallback = (basic or primary or "general").strip().lower()
        return fallback or "general"
    return None


def map_osm_tags_to_canonical(tags: dict[str, str]) -> tuple[str | None, str | None]:
    """Return (canonical_category, matched_osm_tag_kv) for OSM tags."""
    for canonical, definition in CATEGORY_DEFINITIONS.items():
        for key, value in definition.osm_selectors:
            if tags.get(key, "").strip().lower() == value:
                return canonical, f"{key}={value}"
    return None, None
