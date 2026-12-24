import math
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.db.models import CreditLedgerEntry, Workspace, WorkspaceMember


class InsufficientCreditsError(Exception):
    """Raised when a workspace does not have enough credits for an export."""

    def __init__(self, *, required: int, remaining: int) -> None:
        super().__init__(
            f"Insufficient export credits: required {required}, remaining {remaining}"
        )
        self.required = required
        self.remaining = remaining


def current_billing_period(now: datetime | None = None) -> str:
    dt = now or datetime.now(timezone.utc)
    return dt.strftime("%Y-%m")


def calculate_export_credits(row_count: int) -> int:
    """Compute credits required for an export (1 credit per EXPORT_ROWS_PER_CREDIT rows)."""
    if row_count <= 0:
        return 0
    rows_per_credit = max(1, get_settings().export_rows_per_credit)
    return max(1, math.ceil(row_count / rows_per_credit))


def get_credit_balance(session: Session, workspace_id: int) -> int:
    total = session.execute(
        select(func.coalesce(func.sum(CreditLedgerEntry.delta), 0)).where(
            CreditLedgerEntry.workspace_id == workspace_id
        )
    ).scalar_one()
    return int(total or 0)


def ensure_workspace_and_monthly_credits(
    session: Session,
    *,
    slug: str,
    name: str,
    clerk_org_id: str | None = None,
    clerk_user_id: str | None = None,
    email: str | None = None,
    role: str = "owner",
) -> Workspace:
    """Get or create workspace, ensure membership, and idempotently grant monthly credits."""
    clean_slug = slug.strip().lower()
    ws: Workspace | None = None

    if clerk_org_id:
        ws = session.execute(
            select(Workspace).where(Workspace.clerk_org_id == clerk_org_id)
        ).scalar_one_or_none()
    if ws is None:
        ws = session.execute(
            select(Workspace).where(Workspace.slug == clean_slug)
        ).scalar_one_or_none()

    if ws is None:
        settings = get_settings()
        ws = Workspace(
            slug=clean_slug,
            name=name.strip() or clean_slug,
            clerk_org_id=clerk_org_id,
            plan_tier="free",
            monthly_credit_allowance=settings.default_free_monthly_credits,
        )
        session.add(ws)
        session.flush()

    if clerk_user_id:
        member = session.execute(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == ws.id,
                WorkspaceMember.clerk_user_id == clerk_user_id,
            )
        ).scalar_one_or_none()
        if member is None:
            session.add(
                WorkspaceMember(
                    workspace_id=ws.id,
                    clerk_user_id=clerk_user_id,
                    email=email,
                    role=role if role in ("owner", "admin", "member") else "member",
                )
            )
            session.flush()

    # Idempotently grant monthly free credits for the current UTC billing period
    period = current_billing_period()
    existing_grant = session.execute(
        select(CreditLedgerEntry.id).where(
            CreditLedgerEntry.workspace_id == ws.id,
            CreditLedgerEntry.billing_period == period,
            CreditLedgerEntry.entry_type == "monthly_grant",
        )
    ).scalar_one_or_none()

    if existing_grant is None and ws.monthly_credit_allowance > 0:
        balance = get_credit_balance(session, ws.id)
        session.add(
            CreditLedgerEntry(
                workspace_id=ws.id,
                delta=ws.monthly_credit_allowance,
                balance_after=balance + ws.monthly_credit_allowance,
                entry_type="monthly_grant",
                description=f"Monthly {ws.plan_tier} tier allowance ({period})",
                actor_user_id=clerk_user_id,
                billing_period=period,
            )
        )
        session.flush()

    session.commit()
    session.refresh(ws)
    return ws


def deduct_export_credits(
    session: Session,
    *,
    workspace_id: int,
    cost: int,
    export_log_id: int | None,
    actor_user_id: str | None,
    description: str,
) -> int:
    """Deduct export credits and return updated balance. Raises InsufficientCreditsError if low."""
    balance = get_credit_balance(session, workspace_id)
    if cost <= 0:
        return balance
    if balance < cost:
        raise InsufficientCreditsError(required=cost, remaining=balance)

    new_balance = balance - cost
    session.add(
        CreditLedgerEntry(
            workspace_id=workspace_id,
            delta=-cost,
            balance_after=new_balance,
            entry_type="export_deduction",
            description=description,
            export_log_id=export_log_id,
            actor_user_id=actor_user_id,
            billing_period=current_billing_period(),
        )
    )
    session.flush()
    return new_balance


def list_credit_ledger(
    session: Session,
    workspace_id: int,
    limit: int = 20,
) -> list[CreditLedgerEntry]:
    return list(
        session.execute(
            select(CreditLedgerEntry)
            .where(CreditLedgerEntry.workspace_id == workspace_id)
            .order_by(CreditLedgerEntry.created_at.desc(), CreditLedgerEntry.id.desc())
            .limit(limit)
        ).scalars().all()
    )
