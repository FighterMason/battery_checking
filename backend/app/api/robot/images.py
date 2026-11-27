"""机器人照片上传与完成上传（需求 §13.2/§13.3）。"""
from datetime import datetime

from fastapi import (APIRouter, Depends, File, Form, Header, Request, UploadFile)
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.schemas import CompleteUploadRequest
from app.core import idempotency
from app.core.envelope import ok
from app.core.permission import Actor, get_current_robot
from app.domain.image import service as image_service
from app.domain.task import service as task_service
from app.infra.db import get_db
from app.infra.storage.base import get_storage

router = APIRouter(prefix="/robot/tasks", tags=["Robot"])


@router.post("/{task_id}/images")
async def upload_image(
    task_id: str,
    file: UploadFile = File(...),
    shotCode: str = Form(...),
    captureRound: int = Form(..., ge=1),
    attemptNo: int = Form(..., ge=1),
    sha256: str = Form(..., min_length=64, max_length=64),
    fileSize: int = Form(..., ge=1),
    capturedAt: datetime | None = Form(default=None),
    cameraCode: str | None = Form(default=None),
    actor: Actor = Depends(get_current_robot),
    db: Session = Depends(get_db),
):
    task = task_service.get_task_or_404(db, task_id)
    data = await file.read()
    image, duplicated = image_service.receive_image(
        db, get_storage(), task,
        actor_type="ROBOT", actor_id=actor.actor_id,
        robot_code=actor.robot.robotCode,
        shot_code=shotCode, capture_round=captureRound, attempt_no=attemptNo,
        captured_at=capturedAt, camera_code=cameraCode,
        sha256_expected=sha256, file_size_expected=fileSize,
        filename=file.filename or "unknown", data=data,
    )
    return ok({
        "imageId": image.id, "taskId": task.id, "shotCode": image.shotCode,
        "captureRound": image.captureRound, "attemptNo": image.attemptNo,
        "receiveStatus": image.receiveStatus,
        "checksumValid": True, "duplicated": duplicated,
    })


@router.post("/{task_id}/actions/complete-upload")
def complete_upload(
    task_id: str,
    payload: CompleteUploadRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: Actor = Depends(get_current_robot),
    db: Session = Depends(get_db),
):
    task = task_service.get_task_or_404(db, task_id)

    def handler():
        result = image_service.complete_upload(
            db, task, capture_round=payload.captureRound,
            actor_type="ROBOT", actor_id=actor.actor_id,
            robot_code=actor.robot.robotCode)
        return 200, result

    status, body = idempotency.execute(
        db, actor_id=actor.actor_id, key=idempotency_key,
        method="POST", path=request.url.path,
        payload=payload.model_dump(mode="json"), handler=handler)
    return JSONResponse(status_code=status, content=body)
