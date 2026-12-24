import json
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Any
from urllib.parse import parse_qs, unquote, urljoin, urlparse

from backend.services.normalization import normalize_email, normalize_indian_phone

# Boilerplate / junk email domains and local-parts to exclude
_IGNORED_EMAIL_DOMAINS: frozenset[str] = frozenset(
    {
        "example.com",
        "example.org",
        "example.net",
        "sentry.io",
        "sentry.wixpress.com",
        "wixpress.com",
        "wix.com",
        "wordpress.org",
        "wordpress.com",
        "schema.org",
        "googleapis.com",
        "gstatic.com",
        "cloudflare.com",
        "w3.org",
        "yoursite.com",
        "yourdomain.com",
        "domain.com",
        "email.com",
        "test.com",
        "mail.com",
        "gravatar.com",
        "squarespace.com",
        "godaddy.com",
        "shopify.com",
        "jsdelivr.net",
    }
)

_IGNORED_EMAIL_PREFIXES: tuple[str, ...] = (
    "noreply",
    "no-reply",
    "donotreply",
    "do-not-reply",
    "mailer-daemon",
    "postmaster",
    "abuse@",
    "privacy@",
    "dpo@",
    "sentry@",
    "error@",
)

_IGNORED_EMAIL_EXTENSIONS: tuple[str, ...] = (
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".svg",
    ".webp",
    ".ico",
    ".css",
    ".js",
    ".woff",
    ".woff2",
)

_EMAIL_TEXT_RE = re.compile(r"\b[a-zA-Z0-9._%+\-]{1,64}@[a-zA-Z0-9.\-]{2,120}\.[a-zA-Z]{2,12}\b")

# WhatsApp URL patterns (strictly explicit published links only)
_WA_URL_RE = re.compile(
    r"(?:https?://)?(?:www\.|api\.|web\.)?(?:wa\.me/\d{8,15}|whatsapp\.com/send\?[^\s\"'<>]*phone=[+0-9%]+)"
    r"|whatsapp://send\?[^\s\"'<>]*phone=[+0-9%]+",
    re.IGNORECASE,
)

# Explicit Indian business phone patterns in visible page text
# Avoids matching bare 10-digit IDs/timestamps inside HTML/JS.
_PHONE_TEXT_RE = re.compile(
    r"(?:\+91[\s.\-]?\d{2,5}[\s.\-]?\d{5,8}"
    r"|\+91[\s.\-]?[6-9]\d{4}[\s.\-]?\d{5}"
    r"|\b040[\s.\-]\d{4}[\s.\-]?\d{4}\b"
    r"|\b0[1-9]\d{1,3}[\s.\-]\d{6,8}\b"
    r"|\b0[6-9]\d{9}\b"
    r"|\b[6-9]\d{4}[\s.\-]\d{5}\b)"
)

_CONTACT_URL_KEYWORDS: tuple[tuple[str, int], ...] = (
    ("contact-us", 100),
    ("contactus", 95),
    ("contact", 90),
    ("reach-us", 80),
    ("reachus", 75),
    ("get-in-touch", 70),
    ("locations", 50),
    ("about-us", 30),
    ("about", 20),
)

_SKIP_EXTENSIONS: tuple[str, ...] = (
    ".pdf",
    ".jpg",
    ".jpeg",
    ".png",
    ".gif",
    ".webp",
    ".svg",
    ".zip",
    ".mp4",
    ".mp3",
    ".css",
    ".js",
)


def _dedup(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        key = item.strip().lower()
        if key and key not in seen:
            seen.add(key)
            out.append(item.strip())
    return out


class _ContactHTMLParser(HTMLParser):
    """Stdlib HTML parser extracting links, JSON-LD blocks, and visible text."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.skip_depth = 0
        self.in_json_ld = False
        self._json_ld_buf: list[str] = []
        self.json_ld_blocks: list[str] = []
        self.links: list[tuple[str, str]] = []  # (href, anchor_text)
        self.raw_wa_attrs: list[str] = []
        self._current_href: str | None = None
        self._current_anchor_text: list[str] = []
        self.text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}

        if t == "script":
            script_type = attr_map.get("type", "").lower()
            if "ld+json" in script_type:
                self.in_json_ld = True
                self._json_ld_buf = []
            else:
                self.skip_depth += 1
            return

        if t in ("style", "noscript", "svg", "template"):
            self.skip_depth += 1
            return

        if t == "a":
            href = attr_map.get("href", "").strip()
            if href:
                self._current_href = href
                self._current_anchor_text = []

        for attr_name in ("data-href", "data-url", "onclick", "data-whatsapp"):
            val = attr_map.get(attr_name, "")
            if val and ("wa.me" in val.lower() or "whatsapp" in val.lower()):
                self.raw_wa_attrs.append(val)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "script":
            if self.in_json_ld:
                self.json_ld_blocks.append("".join(self._json_ld_buf))
                self.in_json_ld = False
                self._json_ld_buf = []
            elif self.skip_depth > 0:
                self.skip_depth -= 1
            return

        if t in ("style", "noscript", "svg", "template") and self.skip_depth > 0:
            self.skip_depth -= 1
            return

        if t == "a" and self._current_href is not None:
            anchor = " ".join(self._current_anchor_text).strip()
            self.links.append((self._current_href, anchor))
            self._current_href = None
            self._current_anchor_text = []

    def handle_data(self, data: str) -> None:
        if self.in_json_ld:
            self._json_ld_buf.append(data)
            return
        if self.skip_depth > 0:
            return
        text = data.strip()
        if not text:
            return
        self.text_parts.append(text)
        if self._current_href is not None:
            self._current_anchor_text.append(text)


def _extract_whatsapp_phone(raw: str) -> str | None:
    if not raw:
        return None
    s = unquote(raw.strip())
    lower = s.lower()

    if lower.startswith("whatsapp://"):
        parsed = urlparse(s)
        qs = parse_qs(parsed.query)
        if "phone" in qs and qs["phone"]:
            return normalize_indian_phone(qs["phone"][0])
        return None

    candidate = s if "://" in s else f"https://{s}"
    try:
        parsed = urlparse(candidate)
    except ValueError:
        return None

    host = parsed.netloc.lower().removeprefix("www.")
    if host == "wa.me":
        segment = parsed.path.strip("/").split("/")[0]
        if segment.isdigit():
            return normalize_indian_phone(segment)
    elif host in ("api.whatsapp.com", "web.whatsapp.com", "whatsapp.com"):
        qs = parse_qs(parsed.query)
        if "phone" in qs and qs["phone"]:
            return normalize_indian_phone(qs["phone"][0])
    return None


def _is_valid_business_email(email: str) -> bool:
    norm = normalize_email(email)
    if not norm:
        return False
    lower = norm.lower()
    if any(lower.endswith(ext) for ext in _IGNORED_EMAIL_EXTENSIONS):
        return False
    local, _, domain = lower.partition("@")
    if not domain or domain in _IGNORED_EMAIL_DOMAINS:
        return False
    if any(domain.endswith(f".{bad}") for bad in _IGNORED_EMAIL_DOMAINS):
        return False
    if any(local.startswith(pfx.rstrip("@")) for pfx in _IGNORED_EMAIL_PREFIXES):
        return False
    return True


def _walk_json_ld(obj: Any, emails: list[str], phones: list[str], wa_urls: list[str]) -> None:
    if isinstance(obj, list):
        for item in obj:
            _walk_json_ld(item, emails, phones, wa_urls)
        return
    if not isinstance(obj, dict):
        return

    email_val = obj.get("email")
    if isinstance(email_val, str):
        emails.append(email_val)
    elif isinstance(email_val, list):
        emails.extend(str(v) for v in email_val if v)

    tel_val = obj.get("telephone")
    if isinstance(tel_val, str):
        phones.append(tel_val)
    elif isinstance(tel_val, list):
        phones.extend(str(v) for v in tel_val if v)

    same_as = obj.get("sameAs")
    if isinstance(same_as, str):
        wa_urls.append(same_as)
    elif isinstance(same_as, list):
        wa_urls.extend(str(v) for v in same_as if v)

    for v in obj.values():
        if isinstance(v, (dict, list)):
            _walk_json_ld(v, emails, phones, wa_urls)


@dataclass(slots=True)
class ExtractedPageContacts:
    source_url: str
    whatsapp_numbers: list[str] = field(default_factory=list)
    emails: list[str] = field(default_factory=list)
    phones: list[str] = field(default_factory=list)
    links: list[tuple[str, str]] = field(default_factory=list)


def extract_contacts_from_html(html: str, page_url: str) -> ExtractedPageContacts:
    """Extract publicly listed WhatsApp links, business emails, and phones from HTML.

    Never fabricates missing values or converts plain phones into WhatsApp numbers.
    """
    parser = _ContactHTMLParser()
    try:
        parser.feed(html)
        parser.close()
    except Exception:
        pass

    wa_numbers: list[str] = []
    emails: list[str] = []
    phones: list[str] = []

    # 1. Structured anchor hrefs (highest precision)
    for href, _anchor in parser.links:
        h = href.strip()
        hl = h.lower()
        if "wa.me/" in hl or "whatsapp.com/send" in hl or hl.startswith("whatsapp://"):
            num = _extract_whatsapp_phone(h)
            if num:
                wa_numbers.append(num)
        elif hl.startswith("mailto:"):
            addr = h[7:].split("?", 1)[0].strip()
            if _is_valid_business_email(addr):
                emails.append(normalize_email(addr) or addr.lower())
        elif hl.startswith("tel:"):
            raw_tel = unquote(h[4:].split("?", 1)[0].strip())
            norm_tel = normalize_indian_phone(raw_tel)
            if norm_tel:
                phones.append(norm_tel)

    # 2. WhatsApp links inside data-* / onclick attributes
    for attr_val in parser.raw_wa_attrs:
        for match in _WA_URL_RE.findall(attr_val):
            num = _extract_whatsapp_phone(match)
            if num:
                wa_numbers.append(num)

    # 3. JSON-LD structured business schema
    ld_emails: list[str] = []
    ld_phones: list[str] = []
    ld_urls: list[str] = []
    for block in parser.json_ld_blocks:
        try:
            data = json.loads(block)
        except Exception:
            continue
        _walk_json_ld(data, ld_emails, ld_phones, ld_urls)

    for e in ld_emails:
        if _is_valid_business_email(e):
            emails.append(normalize_email(e) or e.lower())
    for p in ld_phones:
        norm_p = normalize_indian_phone(p)
        if norm_p:
            phones.append(norm_p)
    for u in ld_urls:
        num = _extract_whatsapp_phone(u)
        if num:
            wa_numbers.append(num)

    # 4. Visible text patterns (fallback only)
    visible_text = " ".join(parser.text_parts)
    for match in _WA_URL_RE.findall(visible_text):
        num = _extract_whatsapp_phone(match)
        if num:
            wa_numbers.append(num)
    for match in _EMAIL_TEXT_RE.findall(visible_text):
        if _is_valid_business_email(match):
            emails.append(normalize_email(match) or match.lower())
    for match in _PHONE_TEXT_RE.findall(visible_text):
        norm_p = normalize_indian_phone(match)
        if norm_p:
            phones.append(norm_p)

    # Prioritize emails matching the business's own domain
    page_domain = urlparse(page_url).netloc.lower().removeprefix("www.")
    dedup_emails = _dedup(emails)
    if page_domain:
        dedup_emails.sort(
            key=lambda e: 0 if e.endswith(f"@{page_domain}") or e.endswith(f".{page_domain}") else 1
        )

    return ExtractedPageContacts(
        source_url=page_url,
        whatsapp_numbers=_dedup(wa_numbers),
        emails=dedup_emails,
        phones=_dedup(phones),
        links=parser.links,
    )


def discover_contact_urls(
    links: list[tuple[str, str]],
    base_url: str,
    *,
    max_urls: int = 2,
) -> list[str]:
    """Discover up to `max_urls` same-domain /contact or /about pages."""
    if max_urls <= 0:
        return []

    base_parsed = urlparse(base_url)
    base_host = base_parsed.netloc.lower().removeprefix("www.")
    origin = f"{base_parsed.scheme or 'https'}://{base_parsed.netloc}"

    scored: dict[str, int] = {}
    for href, anchor in links:
        hl = href.strip().lower()
        if not hl or hl.startswith(("#", "mailto:", "tel:", "javascript:", "whatsapp:")):
            continue
        abs_url = urljoin(base_url, href).split("#", 1)[0]
        parsed = urlparse(abs_url)
        if parsed.scheme not in ("http", "https"):
            continue
        host = parsed.netloc.lower().removeprefix("www.")
        if host != base_host:
            continue
        path_lower = parsed.path.lower()
        if any(path_lower.endswith(ext) for ext in _SKIP_EXTENSIONS):
            continue
        if abs_url.rstrip("/") == base_url.rstrip("/"):
            continue

        best_score = 0
        anchor_lower = anchor.lower()
        for kw, weight in _CONTACT_URL_KEYWORDS:
            if kw in path_lower:
                best_score = max(best_score, weight)
            elif kw in anchor_lower:
                best_score = max(best_score, weight - 15)

        if best_score > 0:
            scored[abs_url] = max(scored.get(abs_url, 0), best_score)

    ordered = [url for url, _score in sorted(scored.items(), key=lambda kv: (-kv[1], len(kv[0])))]
    if ordered:
        return ordered[:max_urls]

    # Single polite fallback probe if homepage had no explicit contact link
    fallback = f"{origin}/contact"
    if fallback.rstrip("/") != base_url.rstrip("/"):
        return [fallback]
    return []
