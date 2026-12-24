from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.models import RemovalRequest, SuppressionEntry
from backend.db.session import get_db
from backend.models.schemas import (
    RemovalRequestCreate,
    RemovalRequestOut,
    SuppressionEntryCreate,
    SuppressionEntryOut,
)
from backend.services.suppression import SuppressionService

router = APIRouter(prefix="/api/v1/compliance", tags=["Compliance & Opt-Out"])


@router.post(
    "/removal-requests",
    response_model=RemovalRequestOut,
    status_code=status.HTTP_201_CREATED,
)
def submit_removal_request(
    payload: RemovalRequestCreate,
    db: Session = Depends(get_db),
) -> RemovalRequestOut:
    """Public opt-out / removal endpoint. Immediately populates suppression_list."""
    request, suppressed_count = SuppressionService.create_removal_request(
        db,
        reason=payload.reason,
        business_id=payload.business_id,
        business_name=payload.business_name,
        city=payload.city,
        phone=payload.phone,
        website=payload.website,
        email=payload.email,
        requester_name=payload.requester_name,
        requester_email=payload.requester_email,
        requester_role=payload.requester_role,
    )
    out = RemovalRequestOut.model_validate(request)
    out.suppressed_businesses_count = suppressed_count
    return out


@router.get("/removal-requests", response_model=list[RemovalRequestOut])
def list_removal_requests(
    db: Session = Depends(get_db),
) -> list[RemovalRequestOut]:
    rows = db.execute(
        select(RemovalRequest).order_by(RemovalRequest.created_at.desc(), RemovalRequest.id.desc())
    ).scalars().all()
    return [RemovalRequestOut.model_validate(r) for r in rows]


@router.get("/suppression-list", response_model=list[SuppressionEntryOut])
def list_suppression_entries(
    db: Session = Depends(get_db),
) -> list[SuppressionEntryOut]:
    rows = db.execute(
        select(SuppressionEntry)
        .where(SuppressionEntry.is_active.is_(True))
        .order_by(SuppressionEntry.created_at.desc(), SuppressionEntry.id.desc())
    ).scalars().all()
    return [SuppressionEntryOut.model_validate(r) for r in rows]


@router.post(
    "/suppression-list",
    response_model=SuppressionEntryOut,
    status_code=status.HTTP_201_CREATED,
)
def add_suppression_entry(
    payload: SuppressionEntryCreate,
    db: Session = Depends(get_db),
) -> SuppressionEntryOut:
    entry = SuppressionService.add_rule(
        db,
        match_type=payload.match_type,
        match_value=payload.match_value,
        reason=payload.reason,
        requested_by=payload.requested_by or "admin",
    )
    db.commit()
    db.refresh(entry)
    return SuppressionEntryOut.model_validate(entry)


@router.delete("/suppression-list/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_suppression_entry(
    entry_id: int,
    db: Session = Depends(get_db),
) -> None:
    entry = db.get(SuppressionEntry, entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Suppression entry not found")
    entry.is_active = False
    db.commit()
