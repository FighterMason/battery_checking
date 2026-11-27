"""任务接口（需求 §14.2/§14.3）。"""
from fastapi import APIRouter, Depends, Header, Query, Request, UploadFile, File, Form
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from datetime import datetime

from app.api.schemas import (CancelRequest, CompleteUploadRequest,
                             ManualTaskCreateRequest, RetakeRequest)
from app.core import idempotency
from app.core.config import get_settings
from app.core.envelope import ok, page_envelope
from app.core.permission import (Actor, get_current_user, require_roles)
from app.domain.image import service as image_service
from app.domain.ocr.service import latest_ocr_run
from app.domain.report.service import get_latest_report, report_to_dict
from app.domain.task import service as task_service
from app.domain.task.models import TaskStatusLog
from app.infra.db import get_db
from app.infra.storage.base import get_storage

router = APIRouter(tags=["Task"])

OPERATE = ("ADMIN", "OPERATOR")


@router.get("/tasks")
def list_tasks(
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=None, ge=1, le=100),
    status: str | None = Query(default=None),
    packCode: str | None = Query(default=None),
    keyword: str | None = Query(default=None),
    actor: Actor = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    page_size = pageSize or settings.page_size_default
    items, total = task_service.list_tasks(
        db, page=page, page_size=page_size, status=status,
        pack_code=packCode, keyword=keyword)
    return page_envelope(items, page, page_size, total)


@router.post("/tasks", status_code=201)
def create_manual_task(payload: ManualTaskCreateRequest,
                       actor: Actor = Depends(require_roles(*OPERATE)),
                       db: Session = Depends(get_db)):
    task = task_service.create_manual_task(db, station_code=payload.stationCode,
                                           remark=payload.remark,
                                           actor_id=actor.actor_id)
    return ok({"taskId": task.id, "status": task.status})


@router.get("/tasks/{task_id}")
def task_detail(task_id: str, actor: Actor = Depends(get_current_user),
                db: Session = Depends(get_db)):
    task = task_service.get_task_or_404(db, task_id)
    logs = (db.query(TaskStatusLog).filter_by(taskId=task.id)
            .order_by(TaskStatusLog.createdAt).all())
    report = get_latest_report(db, task.id)
    ocr_run = latest_ocr_run(db, task.id)
    images = image_service.list_task_images(db, task.id)
    return ok({
        **task_service.task_to_list_item(db, task),
        "previousStatus": task.previousStatus, "failedStage": task.failedStage,
        "imagesAccepted": task.imagesAccepted,
        "appearanceNote": task.appearanceNote, "reviewComment": task.reviewComment,
        "reviewedAt": task.reviewedAt.isoformat() if task.reviewedAt else None,
        "cancelReason": task.cancelReason, "remark": task.remark,
        "currentImages": images["current"],
        "report": report_to_dict(report) if report else None,
        "latestOcrRun": {
            "ocrRunId": ocr_run.id, "status": ocr_run.status,
            "engineCode": ocr_run.engineCode, "confidence": ocr_run.confidence,
            "durationMs": ocr_run.durationMs,
        } if ocr_run else None,
        "statusLogs": [{
            "fromStatus": log.fromStatus, "toStatus": log.toStatus,
            "trigger": log.trigger, "actorType": log.actorType,
            "reason": log.reason, "requestId": log.requestId,
            "createdAt": log.createdAt.isoformat(),
        } for log in logs],
    })


@router.post("/tasks/{task_id}/actions/cancel")
def cancel_task(task_id: str, payload: CancelRequest, request: Request,
                idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
                actor: Actor = Depends(require_roles(*OPERATE)),
                db: Session = Depends(get_db)):
    task = task_service.get_task_or_404(db, task_id)

    def handler():
        task_service.cancel_task(db, task, reason=payload.reason,
                                 actor_type="USER", actor_id=actor.actor_id)
        return 200, {"taskId": task.id, "status": task.status}

    status, body = idempotency.execute(
        db, actor_id=actor.actor_id, key=idempotency_key,
        method="POST", path=request.url.path,
        payload=payload.model_dump(), handler=handler)
    return JSONResponse(status_code=status, content=body)


@router.post("/tasks/{task_id}/actions/retake")
def retake_task(task_id: str, payload: RetakeRequest,
                actor: Actor = Depends(require_roles("ADMIN", "OPERATOR", "REVIEWER")),
                db: Session = Depends(get_db)):
    """退回补拍（需求 §14.2：ADMIN/OPERATOR/REVIEWER 可操作）。"""
    task = task_service.get_task_or_404(db, task_id)
    task_service.request_retake(db, task, shot_codes=payload.shotCodes,
                                reasons=payload.reasons, comment=payload.comment,
                                actor_id=actor.actor_id)
    return ok({"taskId": task.id, "status": task.status,
               "nextCaptureRound": task.captureRound})


@router.post("/tasks/{task_id}/actions/retry")
def retry_task(task_id: str, actor: Actor = Depends(require_roles(*OPERATE)),
               db: Session = Depends(get_db)):
    task = task_service.get_task_or_404(db, task_id)
    task_service.retry_failed(db, task, actor_id=actor.actor_id)
    return ok({"taskId": task.id, "status": task.status})


@router.get("/tasks/{task_id}/images")
def list_images(task_id: str, actor: Actor = Depends(get_current_user),
                db: Session = Depends(get_db)):
    task_service.get_task_or_404(db, task_id)
    return ok(image_service.list_task_images(db, task_id))


@router.post("/tasks/{task_id}/images")
async def manual_upload_image(
    task_id: str,
    file: UploadFile = File(...),
    shotCode: str = Form(...),
    captureRound: int = Form(..., ge=1),
    attemptNo: int = Form(..., ge=1),
    sha256: str = Form(..., min_length=64, max_length=64),
    fileSize: int = Form(..., ge=1),
    capturedAt: datetime | None = Form(default=None),
    cameraCode: str | None = Form(default=None),
    actor: Actor = Depends(require_roles(*OPERATE)),
    db: Session = Depends(get_db),
):
    """人工上传/补拍，协议与机器人一致（需求 §14.3）。"""
    task = task_service.get_task_or_404(db, task_id)
    data = await file.read()
    image, duplicated = image_service.receive_image(
        db, get_storage(), task,
        actor_type="USER", actor_id=actor.actor_id, robot_code=None,
        shot_code=shotCode, capture_round=captureRound, attempt_no=attemptNo,
        captured_at=capturedAt, camera_code=cameraCode,
        sha256_expected=sha256, file_size_expected=fileSize,
        filename=file.filename or "unknown", data=data,
    )
    return ok({"imageId": image.id, "taskId": task.id, "shotCode": image.shotCode,
               "captureRound": image.captureRound, "attemptNo": image.attemptNo,
               "receiveStatus": image.receiveStatus,
               "checksumValid": True, "duplicated": duplicated})


@router.post("/tasks/{task_id}/actions/complete-upload")
def manual_complete_upload(
    task_id: str, payload: CompleteUploadRequest, request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: Actor = Depends(require_roles(*OPERATE)),
    db: Session = Depends(get_db),
):
    task = task_service.get_task_or_404(db, task_id)

    def handler():
        result = image_service.complete_upload(
            db, task, capture_round=payload.captureRound,
            actor_type="USER", actor_id=actor.actor_id)
        return 200, result

    status, body = idempotency.execute(
        db, actor_id=actor.actor_id, key=idempotency_key,
        method="POST", path=request.url.path,
        payload=payload.model_dump(mode="json"), handler=handler)
    return JSONResponse(status_code=status, content=body)
