"""机器人任务接口（需求 §13.1/§13.4/§13.5/§13.6）。"""
from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.schemas import CancelRequest, RobotTaskCreateRequest
from app.core import errors, idempotency
from app.core.envelope import ok
from app.core.permission import Actor, get_current_robot
from app.domain.report.service import get_latest_report
from app.domain.task import service as task_service
from app.infra.db import get_db

router = APIRouter(prefix="/robot/tasks", tags=["Robot"])


def _check_task_owner(task, actor: Actor) -> None:
    if task.robotCode != actor.robot.robotCode:
        raise errors.permission_denied("任务不属于该设备")


@router.post("", status_code=201)
def create_task(
    payload: RobotTaskCreateRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: Actor = Depends(get_current_robot),
    db: Session = Depends(get_db),
):
    if payload.robotCode != actor.robot.robotCode:
        raise errors.permission_denied("robotCode 与凭证绑定设备不一致")

    def handler():
        task, created = task_service.create_robot_task(
            db, robot_task_no=payload.robotTaskNo, robot_code=payload.robotCode,
            station_code=payload.stationCode, required_shots=payload.requiredShots,
            actor_id=actor.actor_id)
        actor.robot.lastTaskId = task.id
        return (201 if created else 200), {
            "taskId": task.id, "robotTaskNo": task.robotTaskNo,
            "status": task.status, "captureRound": task.captureRound,
            "maxRetakeRounds": task.maxRetakeRounds,
            "receivedAt": task.createdAt.isoformat(),
        }

    status, body = idempotency.execute(
        db, actor_id=actor.actor_id, key=idempotency_key,
        method="POST", path=request.url.path,
        payload=payload.model_dump(mode="json"), handler=handler)
    return JSONResponse(status_code=status, content=body)


@router.get("/{task_id}/status")
def get_status(task_id: str, actor: Actor = Depends(get_current_robot),
               db: Session = Depends(get_db)):
    task = task_service.get_task_or_404(db, task_id)
    _check_task_owner(task, actor)

    missing, retake = [], []
    if task.status == "NEED_RETAKE":
        progress = task_service.photo_progress(db, task.id)
        missing = progress["missingShots"]
    last_error = None
    if task.status == "FAILED":
        last_error = {"failedStage": task.failedStage}

    return ok({
        "taskId": task.id, "robotTaskNo": task.robotTaskNo, "status": task.status,
        "captureRound": task.captureRound, "imagesAccepted": task.imagesAccepted,
        "captureFinished": task.imagesAccepted,
        "reportIssued": task.status == "REPORT_ISSUED",
        "missingShots": missing, "retakeShots": retake,
        "lastError": last_error,
        "updatedAt": task.updatedAt.isoformat(),
    })


@router.get("/{task_id}/result")
def get_result(task_id: str, actor: Actor = Depends(get_current_robot),
               db: Session = Depends(get_db)):
    task = task_service.get_task_or_404(db, task_id)
    _check_task_owner(task, actor)

    report_data = None
    report = get_latest_report(db, task.id)
    if report is not None:
        report_data = {
            "reportId": report.id, "reportNo": report.reportNo,
            "version": report.version, "status": report.status,
            "issuedAt": report.issuedAt.isoformat() if report.issuedAt else None,
            "downloadUrl": f"/api/v1/reports/{report.id}/file",
        }
    return ok({
        "taskId": task.id, "status": task.status,
        "confirmedPackCode": task.confirmedPackCode,
        "reviewedAt": task.reviewedAt.isoformat() if task.reviewedAt else None,
        "report": report_data,
    })


@router.post("/{task_id}/actions/cancel")
def cancel_task(
    task_id: str,
    payload: CancelRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: Actor = Depends(get_current_robot),
    db: Session = Depends(get_db),
):
    task = task_service.get_task_or_404(db, task_id)
    _check_task_owner(task, actor)

    def handler():
        task_service.cancel_task(db, task, reason=payload.reason,
                                 actor_type="ROBOT", actor_id=actor.actor_id)
        return 200, {"taskId": task.id, "status": task.status}

    status, body = idempotency.execute(
        db, actor_id=actor.actor_id, key=idempotency_key,
        method="POST", path=request.url.path,
        payload=payload.model_dump(), handler=handler)
    return JSONResponse(status_code=status, content=body)
