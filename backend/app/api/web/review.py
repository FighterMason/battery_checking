"""复核接口（需求 §14.4）。"""
from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.schemas import ReviewSubmitRequest
from app.core import errors, idempotency
from app.core.envelope import ok
from app.core.permission import Actor, get_current_user, require_roles
from app.domain.ocr.service import latest_ocr_run
from app.domain.review import service as review_service
from app.domain.task import service as task_service
from app.domain.task import state_machine
from app.infra.db import get_db

router = APIRouter(tags=["Review"])

OPERATE = ("ADMIN", "OPERATOR")


@router.get("/tasks/{task_id}/ocr/latest")
def ocr_latest(task_id: str, actor: Actor = Depends(get_current_user),
               db: Session = Depends(get_db)):
    task_service.get_task_or_404(db, task_id)
    run = latest_ocr_run(db, task_id)
    if run is None:
        raise errors.resource_not_found("尚无 OCR 批次")
    return ok({
        "ocrRunId": run.id, "taskId": run.taskId, "imageId": run.imageId,
        "engineCode": run.engineCode, "engineVersion": run.engineVersion,
        "status": run.status, "rawText": run.rawText,
        "confidence": run.confidence, "durationMs": run.durationMs,
        "errorCode": run.errorCode, "errorMessage": run.errorMessage,
        "startedAt": run.startedAt.isoformat(),
        "finishedAt": run.finishedAt.isoformat() if run.finishedAt else None,
    })


@router.get("/tasks/{task_id}/nameplate-fields")
def nameplate_fields(task_id: str, actor: Actor = Depends(get_current_user),
                     db: Session = Depends(get_db)):
    task = task_service.get_task_or_404(db, task_id)
    return ok(review_service.list_fields(db, task))


@router.get("/tasks/{task_id}/change-logs")
def change_logs(task_id: str, actor: Actor = Depends(get_current_user),
                db: Session = Depends(get_db)):
    """字段修改留痕查询（需求 §10.8；按编码追溯 AC-FLOW-08）。"""
    from app.domain.ocr.models import FieldChangeLog
    task_service.get_task_or_404(db, task_id)
    rows = (db.query(FieldChangeLog)
            .filter(FieldChangeLog.taskId == task_id)
            .order_by(FieldChangeLog.createdAt.desc())
            .all())
    return ok({"items": [{
        "fieldCode": r.fieldCode, "oldValue": r.oldValue,
        "newValue": r.newValue, "modifyReason": r.modifyReason,
        "modifiedBy": r.modifiedBy,
        "createdAt": r.createdAt.isoformat(),
    } for r in rows]})


@router.put("/tasks/{task_id}/review")
def save_review(task_id: str, payload: ReviewSubmitRequest,
                actor: Actor = Depends(require_roles(*OPERATE)),
                db: Session = Depends(get_db)):
    task = task_service.get_task_or_404(db, task_id)
    review_service.save_review(
        db, task,
        fields_input=[f.model_dump() for f in payload.fields],
        appearance_note=payload.appearanceNote, review_comment=payload.reviewComment,
        actor_id=actor.actor_id)
    return ok({"taskId": task.id, "status": task.status})


@router.post("/tasks/{task_id}/actions/reprocess-ocr", status_code=202)
def reprocess_ocr(task_id: str, actor: Actor = Depends(require_roles(*OPERATE)),
                  db: Session = Depends(get_db)):
    task = task_service.get_task_or_404(db, task_id)
    if task.status not in ("WAITING_REVIEW", "MANUAL_PROCESSING", "FAILED"):
        raise errors.task_status_conflict(f"状态 {task.status} 不允许重新识别")
    if task.status == "FAILED":
        if task.failedStage != "OCR":
            raise errors.task_status_conflict("失败阶段不是 OCR，请使用重试接口")
        state_machine.transition(db, task, "PROCESSING", trigger="ocr.reprocess",
                                 actor_type="USER", actor_id=actor.actor_id)
    else:
        state_machine.transition(db, task, "PROCESSING", trigger="ocr.reprocess",
                                 actor_type="USER", actor_id=actor.actor_id)
    from app.worker.queue import enqueue
    enqueue("ocr", {"taskId": task.id})
    return ok({"taskId": task.id, "status": task.status})


@router.post("/tasks/{task_id}/actions/confirm-review")
def confirm_review(
    task_id: str, payload: ReviewSubmitRequest, request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: Actor = Depends(require_roles(*OPERATE)),
    db: Session = Depends(get_db),
):
    task = task_service.get_task_or_404(db, task_id)

    def handler():
        result = review_service.confirm_review(
            db, task,
            fields_input=[f.model_dump() for f in payload.fields],
            appearance_note=payload.appearanceNote,
            review_comment=payload.reviewComment,
            actor_id=actor.actor_id)
        return 200, result

    status, body = idempotency.execute(
        db, actor_id=actor.actor_id, key=idempotency_key,
        method="POST", path=request.url.path,
        payload=payload.model_dump(mode="json"), handler=handler)
    return JSONResponse(status_code=status, content=body)
