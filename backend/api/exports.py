from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.api.businesses import parse_filter_params
from backend.auth.clerk import AuthContext, get_current_auth
from backend.db.models import ExportLog
from backend.db.session import get_db
from backend.exports.exporter import generate_export
from backend.models.schemas import BusinessFilterParams, ExportLogOut
from backend.services.credits import InsufficientCreditsError

router = APIRouter(prefix="/api/v1/exports", tags=["Exports"])


def _run_metered_export(
    *,
    export_format: str,
    filters: BusinessFilterParams,
    requested_by: str,
    auth: AuthContext,
    db: Session,
) -> Response:
    try:
        data, filename, media_type, log_entry, deducted, remaining = generate_export(
            db,
            filters,
            export_format,  # type: ignore[arg-type]
            requested_by=requested_by,
            workspace_id=auth.workspace_id,
            actor_user_id=auth.user_id,
        )
    except InsufficientCreditsError as exc:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail={
                "error": "insufficient_credits",
                "message": str(exc),
                "required": exc.required,
                "remaining": exc.remaining,
            },
        ) from exc

    headers = {
        "Content-Disposition": f'attachment; filename="{filename}"',
        "X-Export-Log-Id": str(log_entry.id),
        "X-Export-Row-Count": str(log_entry.row_count),
        "X-Export-SHA256": log_entry.file_sha256,
        "X-Credits-Deducted": str(deducted),
        "X-Credits-Remaining": str(remaining if remaining is not None else ""),
    }
    return Response(content=data, media_type=media_type, headers=headers)


@router.get("/xlsx")
def export_xlsx(
    filters: BusinessFilterParams = Depends(parse_filter_params),
    x_requested_by: str = Header(default="anonymous", alias="X-Requested-By"),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> Response:
    return _run_metered_export(
        export_format="xlsx",
        filters=filters,
        requested_by=x_requested_by if x_requested_by != "anonymous" else auth.user_id,
        auth=auth,
        db=db,
    )


@router.get("/csv")
def export_csv(
    filters: BusinessFilterParams = Depends(parse_filter_params),
    x_requested_by: str = Header(default="anonymous", alias="X-Requested-By"),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> Response:
    return _run_metered_export(
        export_format="csv",
        filters=filters,
        requested_by=x_requested_by if x_requested_by != "anonymous" else auth.user_id,
        auth=auth,
        db=db,
    )


@router.get("/logs", response_model=list[ExportLogOut])
def list_export_logs(
    limit: int = Query(default=50, ge=1, le=200),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[ExportLogOut]:
    """Workspace-isolated export audit logs."""
    rows = db.execute(
        select(ExportLog)
        .where(ExportLog.workspace_id == auth.workspace_id)
        .order_by(ExportLog.created_at.desc(), ExportLog.id.desc())
        .limit(limit)
    ).scalars().all()
    return [ExportLogOut.model_validate(r) for r in rows]
