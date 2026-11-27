"""审计日志查询（需求 §14.6，P1）：仅 ADMIN。"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.envelope import page_envelope
from app.core.permission import Actor, require_roles
from app.domain.audit.models import AuditLog
from app.infra.db import get_db

router = APIRouter(tags=["Audit"])


@router.get("/audit-logs")
def list_audit_logs(
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=None, ge=1, le=100),
    requestId: str | None = Query(default=None),
    action: str | None = Query(default=None),
    actorId: str | None = Query(default=None),
    actor: Actor = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    page_size = pageSize or settings.page_size_default
    q = db.query(AuditLog)
    if requestId:
        q = q.filter(AuditLog.requestId == requestId)
    if action:
        q = q.filter(AuditLog.action == action)
    if actorId:
        q = q.filter(AuditLog.actorId == actorId)
    total = q.count()
    rows = (q.order_by(AuditLog.createdAt.desc())
            .offset((page - 1) * page_size).limit(page_size).all())
    items = [{
        "auditId": r.id, "actorType": r.actorType, "actorId": r.actorId,
        "action": r.action, "objectType": r.objectType, "objectId": r.objectId,
        "result": r.result, "sourceIp": r.sourceIp, "requestId": r.requestId,
        "summary": r.summary, "createdAt": r.createdAt.isoformat(),
    } for r in rows]
    return page_envelope(items, page, page_size, total)
