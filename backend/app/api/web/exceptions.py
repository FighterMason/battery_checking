"""异常中心接口（需求 §14.6）。"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.schemas import ExceptionCloseRequest
from app.core.config import get_settings
from app.core.envelope import ok, page_envelope
from app.core.permission import Actor, require_roles
from app.domain.audit import service as audit
from app.domain.exception import service as exception_service
from app.infra.db import get_db

router = APIRouter(tags=["Exception"])

ROLES = ("ADMIN", "OPERATOR", "REVIEWER")


@router.get("/exceptions")
def list_exceptions(
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=None, ge=1, le=100),
    status: str | None = Query(default=None),
    taskId: str | None = Query(default=None),
    exceptionType: str | None = Query(default=None),
    actor: Actor = Depends(require_roles(*ROLES)),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    page_size = pageSize or settings.page_size_default
    rows, total = exception_service.list_exceptions(
        db, page=page, page_size=page_size, status=status,
        task_id=taskId, exception_type=exceptionType)
    return page_envelope([exception_service.to_dict(e) for e in rows],
                         page, page_size, total)


@router.post("/exceptions/{exception_id}/actions/claim")
def claim_exception(exception_id: str,
                    actor: Actor = Depends(require_roles(*ROLES)),
                    db: Session = Depends(get_db)):
    exc = exception_service.get_or_404(db, exception_id)
    exception_service.claim(db, exc, actor_id=actor.actor_id)
    audit.emit(db, actor_type="USER", actor_id=actor.actor_id,
               action="exception.claimed", object_type="exception",
               object_id=exc.id)
    return ok(exception_service.to_dict(exc))


@router.post("/exceptions/{exception_id}/actions/close")
def close_exception(exception_id: str, payload: ExceptionCloseRequest,
                    actor: Actor = Depends(require_roles(*ROLES)),
                    db: Session = Depends(get_db)):
    exc = exception_service.get_or_404(db, exception_id)
    exception_service.close(db, exc, resolution=payload.resolution,
                            actor_id=actor.actor_id)
    audit.emit(db, actor_type="USER", actor_id=actor.actor_id,
               action="exception.closed", object_type="exception",
               object_id=exc.id, summary={"resolution": payload.resolution})
    return ok(exception_service.to_dict(exc))
