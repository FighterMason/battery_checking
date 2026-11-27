"""报告接口（需求 §14.5）。"""
from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import JSONResponse, Response
from sqlalchemy.orm import Session

from app.api.schemas import IssueRequest, RejectRequest, ReviseRequest, VoidRequest
from app.core import errors, idempotency
from app.core.config import get_settings
from app.core.envelope import ok, page_envelope
from app.core.permission import Actor, get_current_user, require_roles
from app.domain.audit import service as audit
from app.domain.report import service as report_service
from app.domain.report.models import Report
from app.domain.task import service as task_service
from app.infra.db import get_db
from app.infra.storage.base import get_storage

router = APIRouter(tags=["Report"])

OPERATE = ("ADMIN", "OPERATOR")
ISSUE_ROLES = ("ADMIN", "REVIEWER")


@router.get("/reports")
def list_reports(
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=None, ge=1, le=100),
    packCode: str | None = Query(default=None),
    status: str | None = Query(default=None),
    actor: Actor = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    page_size = pageSize or settings.page_size_default
    q = db.query(Report)
    if status:
        q = q.filter(Report.status == status)
    if packCode:
        from app.domain.task.models import InboundTask
        task_ids = [t.id for t in db.query(InboundTask)
                    .filter(InboundTask.confirmedPackCode.like(f"%{packCode}%")).all()]
        q = q.filter(Report.taskId.in_(task_ids or ["__none__"]))
    total = q.count()
    rows = (q.order_by(Report.createdAt.desc())
            .offset((page - 1) * page_size).limit(page_size).all())
    return page_envelope([report_service.report_to_dict(r) for r in rows],
                         page, page_size, total)


@router.get("/reports/{report_id}")
def report_detail(report_id: str, actor: Actor = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    report = db.get(Report, report_id)
    if report is None:
        raise errors.resource_not_found("报告不存在")
    return ok(report_service.report_to_dict(report, with_snapshot=True))


@router.get("/reports/{report_id}/file")
def report_file(report_id: str, actor: Actor = Depends(get_current_user),
                db: Session = Depends(get_db)):
    report = db.get(Report, report_id)
    if report is None or not report.storageKey:
        raise errors.resource_not_found("报告文件不存在")
    pdf = get_storage().get(report.storageKey)
    audit.emit(db, actor_type="USER", actor_id=actor.actor_id,
               action="report.downloaded", object_type="report", object_id=report.id,
               summary={"reportNo": report.reportNo})
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition":
                             f'inline; filename="{report.reportNo}_v{report.version}.pdf"'})


@router.post("/reports/{report_id}/actions/issue")
def issue_report(
    report_id: str, payload: IssueRequest, request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: Actor = Depends(require_roles(*ISSUE_ROLES)),
    db: Session = Depends(get_db),
):
    report = db.get(Report, report_id)
    if report is None:
        raise errors.resource_not_found("报告不存在")

    def handler():
        report_service.issue(db, report, actor_id=actor.actor_id,
                             comment=payload.comment)
        return 200, {"reportId": report.id, "reportNo": report.reportNo,
                     "status": report.status,
                     "issuedAt": report.issuedAt.isoformat()}

    status, body = idempotency.execute(
        db, actor_id=actor.actor_id, key=idempotency_key,
        method="POST", path=request.url.path,
        payload=payload.model_dump(), handler=handler)
    return JSONResponse(status_code=status, content=body)


@router.post("/reports/{report_id}/actions/reject")
def reject_report(report_id: str, payload: RejectRequest,
                  actor: Actor = Depends(require_roles(*ISSUE_ROLES)),
                  db: Session = Depends(get_db)):
    report = db.get(Report, report_id)
    if report is None:
        raise errors.resource_not_found("报告不存在")
    report_service.reject(db, report, target_status=payload.targetStatus,
                          reason=payload.reason, actor_id=actor.actor_id)
    return ok({"reportId": report.id, "taskStatus": payload.targetStatus})


@router.post("/reports/{report_id}/actions/void")
def void_report(
    report_id: str, payload: VoidRequest, request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: Actor = Depends(require_roles(*ISSUE_ROLES)),
    db: Session = Depends(get_db),
):
    report = db.get(Report, report_id)
    if report is None:
        raise errors.resource_not_found("报告不存在")

    def handler():
        report_service.void(db, report, reason=payload.reason,
                            actor_id=actor.actor_id)
        return 200, {"reportId": report.id, "status": report.status}

    status, body = idempotency.execute(
        db, actor_id=actor.actor_id, key=idempotency_key,
        method="POST", path=request.url.path,
        payload=payload.model_dump(), handler=handler)
    return JSONResponse(status_code=status, content=body)


@router.post("/reports/{report_id}/actions/revise", status_code=201)
def revise_report(
    report_id: str, payload: ReviseRequest, request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: Actor = Depends(require_roles(*ISSUE_ROLES)),
    db: Session = Depends(get_db),
):
    report = db.get(Report, report_id)
    if report is None:
        raise errors.resource_not_found("报告不存在")

    def handler():
        new_report = report_service.revise(db, report, reason=payload.reason,
                                           actor_id=actor.actor_id)
        return 201, report_service.report_to_dict(new_report)

    status, body = idempotency.execute(
        db, actor_id=actor.actor_id, key=idempotency_key,
        method="POST", path=request.url.path,
        payload=payload.model_dump(), handler=handler)
    return JSONResponse(status_code=status, content=body)


@router.post("/tasks/{task_id}/report/generate")
def regenerate_report(
    task_id: str, request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: Actor = Depends(require_roles(*OPERATE)),
    db: Session = Depends(get_db),
):
    task = task_service.get_task_or_404(db, task_id)

    def handler():
        report = report_service.generate_draft(db, task, actor_id=actor.actor_id)
        return 200, report_service.report_to_dict(report)

    status, body = idempotency.execute(
        db, actor_id=actor.actor_id, key=idempotency_key,
        method="POST", path=request.url.path,
        payload={"taskId": task_id}, handler=handler)
    return JSONResponse(status_code=status, content=body)
