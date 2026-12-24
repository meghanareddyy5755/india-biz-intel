from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.auth.clerk import AuthContext, get_current_auth
from backend.db.session import get_db
from backend.models.schemas import CreditLedgerEntryOut, WorkspaceMeOut
from backend.services.credits import (
    current_billing_period,
    get_credit_balance,
    list_credit_ledger,
)

router = APIRouter(prefix="/api/v1/workspaces", tags=["Workspaces & Credits"])


@router.get("/me", response_model=WorkspaceMeOut)
def get_my_workspace(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> WorkspaceMeOut:
    balance = get_credit_balance(db, auth.workspace_id)
    ledger = list_credit_ledger(db, auth.workspace_id, limit=20)
    return WorkspaceMeOut(
        id=auth.workspace_id,
        slug=auth.workspace_slug,
        name=auth.workspace_name,
        plan_tier=auth.plan_tier,
        monthly_credit_allowance=auth.monthly_credit_allowance,
        credits_remaining=balance,
        billing_period=current_billing_period(),
        auth_mode=auth.auth_mode,
        user_id=auth.user_id,
        role=auth.role,
        recent_ledger=[CreditLedgerEntryOut.model_validate(e) for e in ledger],
    )
