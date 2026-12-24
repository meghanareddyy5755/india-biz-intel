from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.models import Business, RemovalRequest, SuppressionEntry
from backend.services.normalization import (
    make_name_city_key,
    normalize_email,
    normalize_indian_phone,
    normalize_name,
    normalize_website,
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _normalize_match_value(match_type: str, value: str) -> str:
    v = value.strip()
    if match_type in ("phone", "whatsapp"):
        return normalize_indian_phone(v) or v
    if match_type == "email":
        return normalize_email(v) or v.lower()
    if match_type == "website_domain":
        _, domain = normalize_website(v)
        return domain or v.lower().removeprefix("www.")
    if match_type == "business_name_city":
        if "|" in v:
            left, right = v.split("|", 1)
            return make_name_city_key(left, right)
        return normalize_name(v)
    return v


@dataclass(slots=True)
class ActiveSuppressionRules:
    """In-memory snapshot of active suppression_list rows for O(1) batch checks."""

    business_ids: set[int] = field(default_factory=set)
    phones: set[str] = field(default_factory=set)
    whatsapps: set[str] = field(default_factory=set)
    emails: set[str] = field(default_factory=set)
    website_domains: set[str] = field(default_factory=set)
    source_ids: set[str] = field(default_factory=set)
    name_city_keys: set[str] = field(default_factory=set)

    def matches(
        self,
        *,
        business_id: int | None = None,
        phone_e164: str | None = None,
        whatsapp_e164: str | None = None,
        email: str | None = None,
        website_domain: str | None = None,
        source_ids: list[str] | None = None,
        business_name: str | None = None,
        city: str | None = None,
    ) -> bool:
        if business_id is not None and int(business_id) in self.business_ids:
            return True
        if phone_e164:
            norm_phone = normalize_indian_phone(phone_e164) or phone_e164
            if norm_phone in self.phones:
                return True
        if whatsapp_e164:
            norm_wa = normalize_indian_phone(whatsapp_e164) or whatsapp_e164
            if norm_wa in self.whatsapps or norm_wa in self.phones:
                return True
        if email:
            norm_email = normalize_email(email) or email.lower()
            if norm_email in self.emails:
                return True
        if website_domain:
            norm_dom = website_domain.lower().removeprefix("www.")
            if norm_dom in self.website_domains:
                return True
        if source_ids:
            for sid in source_ids:
                if sid and str(sid).strip() in self.source_ids:
                    return True
        if business_name and city:
            if make_name_city_key(business_name, city) in self.name_city_keys:
                return True
        return False

    def matches_business(self, biz: Business) -> bool:
        source_ids: list[str] = []
        for ref in biz.source_refs or []:
            if isinstance(ref, dict) and ref.get("source_record_id"):
                source_ids.append(str(ref["source_record_id"]))
                if ref.get("source_name"):
                    source_ids.append(f"{ref['source_name']}:{ref['source_record_id']}")
        return self.matches(
            business_id=biz.id,
            phone_e164=biz.phone_e164,
            whatsapp_e164=biz.whatsapp_e164,
            email=biz.email,
            website_domain=biz.website_domain,
            source_ids=source_ids,
            business_name=biz.business_name,
            city=biz.city,
        )


class SuppressionService:
    """Enforces suppression_list rules on ingestion, search, export, and opt-outs."""

    @staticmethod
    def get_active_rule_sets(session: Session) -> ActiveSuppressionRules:
        rules = ActiveSuppressionRules()
        entries = session.execute(
            select(SuppressionEntry).where(SuppressionEntry.is_active.is_(True))
        ).scalars().all()

        for entry in entries:
            val = _normalize_match_value(entry.match_type, entry.match_value)
            if entry.match_type == "business_id":
                try:
                    rules.business_ids.add(int(val))
                except ValueError:
                    continue
            elif entry.match_type == "phone":
                rules.phones.add(val)
            elif entry.match_type == "whatsapp":
                rules.whatsapps.add(val)
            elif entry.match_type == "email":
                rules.emails.add(val)
            elif entry.match_type == "website_domain":
                rules.website_domains.add(val)
            elif entry.match_type == "source_id":
                rules.source_ids.add(val)
            elif entry.match_type == "business_name_city":
                rules.name_city_keys.add(val)
        return rules

    @classmethod
    def is_suppressed(
        cls,
        session: Session,
        *,
        business_id: int | None = None,
        phone_e164: str | None = None,
        whatsapp_e164: str | None = None,
        email: str | None = None,
        website_domain: str | None = None,
        source_ids: list[str] | None = None,
        business_name: str | None = None,
        city: str | None = None,
    ) -> bool:
        rules = cls.get_active_rule_sets(session)
        return rules.matches(
            business_id=business_id,
            phone_e164=phone_e164,
            whatsapp_e164=whatsapp_e164,
            email=email,
            website_domain=website_domain,
            source_ids=source_ids,
            business_name=business_name,
            city=city,
        )

    @staticmethod
    def add_rule(
        session: Session,
        *,
        match_type: str,
        match_value: str,
        reason: str,
        requested_by: str | None = None,
        removal_request_id: int | None = None,
    ) -> SuppressionEntry:
        normalized_value = _normalize_match_value(match_type, match_value)
        existing = session.execute(
            select(SuppressionEntry).where(
                SuppressionEntry.match_type == match_type,
                SuppressionEntry.match_value == normalized_value,
            )
        ).scalar_one_or_none()
        if existing is not None:
            existing.is_active = True
            existing.reason = reason
            if removal_request_id is not None:
                existing.removal_request_id = removal_request_id
            session.flush()
            return existing

        entry = SuppressionEntry(
            match_type=match_type,
            match_value=normalized_value,
            reason=reason,
            requested_by=requested_by,
            removal_request_id=removal_request_id,
            is_active=True,
        )
        session.add(entry)
        session.flush()
        return entry

    @classmethod
    def create_removal_request(
        cls,
        session: Session,
        *,
        reason: str,
        business_id: int | None = None,
        business_name: str | None = None,
        city: str | None = None,
        phone: str | None = None,
        website: str | None = None,
        email: str | None = None,
        requester_name: str | None = None,
        requester_email: str | None = None,
        requester_role: str | None = None,
    ) -> tuple[RemovalRequest, int]:
        """Persist removal request, populate suppression_list, and suppress matching rows."""
        norm_phone = normalize_indian_phone(phone) if phone else None
        _, norm_domain = normalize_website(website) if website else (None, None)
        norm_email = normalize_email(email) if email else None

        target_biz = session.get(Business, business_id) if business_id else None
        if target_biz is not None:
            business_name = business_name or target_biz.business_name
            city = city or target_biz.city
            norm_phone = norm_phone or target_biz.phone_e164
            norm_domain = norm_domain or target_biz.website_domain
            norm_email = norm_email or target_biz.email

        now = _utcnow()
        request = RemovalRequest(
            business_id=business_id,
            business_name=business_name.strip() if business_name else None,
            city=city.strip() if city else None,
            phone_e164=norm_phone,
            website_domain=norm_domain,
            email=norm_email,
            requester_name=requester_name.strip() if requester_name else None,
            requester_email=normalize_email(requester_email) if requester_email else None,
            requester_role=requester_role.strip() if requester_role else None,
            reason=reason.strip(),
            status="verified_suppressed",
            processed_at=now,
        )
        session.add(request)
        session.flush()

        requested_by = requester_email or requester_name or "public_opt_out"
        if business_id is not None:
            cls.add_rule(
                session,
                match_type="business_id",
                match_value=str(business_id),
                reason=reason.strip(),
                requested_by=requested_by,
                removal_request_id=request.id,
            )
        if norm_phone:
            cls.add_rule(
                session,
                match_type="phone",
                match_value=norm_phone,
                reason=reason.strip(),
                requested_by=requested_by,
                removal_request_id=request.id,
            )
        if norm_domain:
            cls.add_rule(
                session,
                match_type="website_domain",
                match_value=norm_domain,
                reason=reason.strip(),
                requested_by=requested_by,
                removal_request_id=request.id,
            )
        if norm_email:
            cls.add_rule(
                session,
                match_type="email",
                match_value=norm_email,
                reason=reason.strip(),
                requested_by=requested_by,
                removal_request_id=request.id,
            )
        if business_name and city:
            cls.add_rule(
                session,
                match_type="business_name_city",
                match_value=make_name_city_key(business_name, city),
                reason=reason.strip(),
                requested_by=requested_by,
                removal_request_id=request.id,
            )

        # Immediately mark matching businesses as suppressed
        rules = cls.get_active_rule_sets(session)
        candidates = session.execute(
            select(Business).where(Business.is_suppressed.is_(False))
        ).scalars().all()
        suppressed_count = 0
        for biz in candidates:
            if rules.matches_business(biz):
                biz.is_suppressed = True
                biz.suppressed_at = now
                suppressed_count += 1

        session.commit()
        session.refresh(request)
        return request, suppressed_count
