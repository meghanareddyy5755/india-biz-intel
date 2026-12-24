from collections import Counter
from dataclasses import asdict, dataclass, field
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.db.models import Business
from backend.services.normalization import (
    classify_state_from_pin,
    extract_locality,
    extract_pin_code,
    normalize_name,
)


@dataclass(slots=True)
class RenormalizeReport:
    city: str
    total_active: int = 0
    before_with_locality: int = 0
    after_with_locality: int = 0
    localities_updated: int = 0
    pins_extracted: int = 0
    states_retagged: int = 0
    retag_transitions: dict[str, int] = field(default_factory=dict)
    by_state_after: dict[str, int] = field(default_factory=dict)
    kokapet_count: int = 0
    top_localities: list[dict[str, Any]] = field(default_factory=list)

    @property
    def before_pct(self) -> float:
        return round(100.0 * self.before_with_locality / self.total_active, 1) if self.total_active else 0.0

    @property
    def after_pct(self) -> float:
        return round(100.0 * self.after_with_locality / self.total_active, 1) if self.total_active else 0.0

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["before_pct"] = self.before_pct
        data["after_pct"] = self.after_pct
        return data

    def format_text(self) -> str:
        lines = [
            "=" * 68,
            f"RE-NORMALIZATION REPORT — {self.city}",
            "=" * 68,
            f"Total active businesses       : {self.total_active}",
            f"States re-tagged via PIN      : {self.states_retagged}",
        ]
        if self.retag_transitions:
            lines.append(f"State transitions             : {self.retag_transitions}")
        lines.extend(
            [
                f"Locality coverage (before)    : {self.before_with_locality} ({self.before_pct}%)",
                f"Locality coverage (after)     : {self.after_with_locality} ({self.after_pct}%)",
                f"Records updated with locality : {self.localities_updated}",
                f"Missing PINs extracted        : {self.pins_extracted}",
                f"Kokapet businesses            : {self.kokapet_count}",
            ]
        )
        if self.by_state_after:
            lines.append(f"By state (after)              : {self.by_state_after}")
        if self.top_localities:
            top_str = ", ".join(
                f"{item['locality']} ({item['count']})" for item in self.top_localities[:10]
            )
            lines.append(f"Top localities                : {top_str}")
        lines.append("=" * 68)
        return "\n".join(lines)


def renormalize_localities(
    session: Session,
    city: str | None = "Hyderabad",
) -> RenormalizeReport:
    """Re-normalize states (via India Post PIN prefix), PIN codes, and localities on active rows."""
    stmt = select(Business).where(Business.is_suppressed.is_(False))
    if city:
        stmt = stmt.where(func.lower(Business.city) == city.strip().lower())

    rows = list(session.execute(stmt).scalars().all())
    report = RenormalizeReport(city=city or "All States & Cities", total_active=len(rows))
    loc_counts: Counter[str] = Counter()
    state_counts: Counter[str] = Counter()
    transitions: Counter[str] = Counter()

    for biz in rows:
        if not biz.pin_code and biz.complete_address:
            extracted_pin = extract_pin_code(None, biz.complete_address)
            if extracted_pin:
                biz.pin_code = extracted_pin
                report.pins_extracted += 1

        # Auto-correct state from India Post PIN prefix (fixes overlapping bboxes like AP/Telangana)
        if biz.pin_code:
            pin_state = classify_state_from_pin(biz.pin_code)
            if pin_state and pin_state != biz.state:
                old_state = biz.state
                biz.state = pin_state
                report.states_retagged += 1
                transitions[f"{old_state} -> {pin_state}"] += 1
                if biz.city and normalize_name(biz.city) == normalize_name(old_state):
                    biz.city = "Hyderabad" if biz.pin_code.startswith("500") else pin_state

        city_norm = normalize_name(biz.city)
        had_real_locality = bool(biz.locality and normalize_name(biz.locality) != city_norm)
        if had_real_locality:
            report.before_with_locality += 1

        if not had_real_locality:
            new_locality = extract_locality(
                biz.locality,
                biz.complete_address,
                biz.city,
                pin_code=biz.pin_code,
            )
            if new_locality and normalize_name(new_locality) != city_norm:
                biz.locality = new_locality
                report.localities_updated += 1

        if biz.locality and normalize_name(biz.locality) != city_norm:
            report.after_with_locality += 1
            loc_counts[biz.locality] += 1
            if normalize_name(biz.locality) == "kokapet":
                report.kokapet_count += 1

        state_counts[biz.state] += 1

    session.commit()
    report.retag_transitions = dict(transitions.most_common())
    report.by_state_after = dict(state_counts.most_common())
    report.top_localities = [
        {"locality": loc, "count": cnt} for loc, cnt in loc_counts.most_common(12)
    ]
    return report
