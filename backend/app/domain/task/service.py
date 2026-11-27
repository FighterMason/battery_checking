"""任务服务：创建（机器人/人工）、查询、取消。"""
from datetime import datetime

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core import errors
from app.core.config import get_settings
from app.core.ids import new_id
from app.domain.audit import service as audit
from app.domain.image.models import TaskImage
from app.domain.ocr.models import OcrRun
from app.domain.report.models import Report
from app.domain.task import state_machine
from app.domain.task.models import InboundTask


def create_robot_task(
    db: Session,
    *,
    robot_task_no: str,
    robot_code: str,
    station_code: str,
    required_shots: list[str] | None,
    actor_id: str,
) -> tuple[InboundTask, bool]:
    """创建机器人任务。重复 robotCode+robotTaskNo 返回原任务（需求 §TASK-06）。

    返回 (task, created)。
    """
    settings = get_settings()
    if required_shots:
        missing = set(settings.required_shot_list) - set(required_shots)
        if missing:
            raise errors.validation_error(
                "requiredShots 缺少必需方位", {"missing": sorted(missing)})

    existing = (db.query(InboundTask)
                .filter_by(robotCode=robot_code, robotTaskNo=robot_task_no)
                .first())
    if existing:
        return existing, False

    task = InboundTask(
        id=new_id("BT"), robotTaskNo=robot_task_no, robotCode=robot_code,
        stationCode=station_code, source="ROBOT", status="CAPTURING",
        captureRound=1, maxRetakeRounds=settings.max_retake_rounds,
    )
    db.add(task)
    db.flush()
    state_machine_log_creation(db, task, actor_type="ROBOT", actor_id=actor_id)
    audit.emit(db, actor_type="ROBOT", actor_id=actor_id, action="task.created",
               object_type="task", object_id=task.id,
               summary={"robotTaskNo": robot_task_no})
    return task, True


def create_manual_task(db: Session, *, station_code: str, remark: str | None,
                       actor_id: str) -> InboundTask:
    settings = get_settings()
    task = InboundTask(
        id=new_id("BT"), robotTaskNo=None, robotCode=None,
        stationCode=station_code, source="MANUAL", status="CAPTURING",
        captureRound=1, maxRetakeRounds=settings.max_retake_rounds,
        remark=remark,
    )
    db.add(task)
    db.flush()
    state_machine_log_creation(db, task, actor_type="USER", actor_id=actor_id)
    audit.emit(db, actor_type="USER", actor_id=actor_id, action="task.created",
               object_type="task", object_id=task.id, summary={"source": "MANUAL"})
    return task


def state_machine_log_creation(db: Session, task: InboundTask, *,
                               actor_type: str, actor_id: str) -> None:
    """创建即初始状态，写一条状态日志保持轨迹完整。"""
    from app.domain.task.models import TaskStatusLog
    from app.core.envelope import get_request_id
    db.add(TaskStatusLog(
        id=new_id("LOG"), taskId=task.id, fromStatus=None, toStatus="CAPTURING",
        trigger="task.created", actorType=actor_type, actorId=actor_id,
        requestId=get_request_id(),
    ))


def get_task_or_404(db: Session, task_id: str) -> InboundTask:
    task = db.get(InboundTask, task_id)
    if task is None:
        raise errors.task_not_found()
    return task


def cancel_task(db: Session, task: InboundTask, *, reason: str, actor_type: str,
                actor_id: str) -> InboundTask:
    if task.status == "REPORT_ISSUED":
        raise errors.task_already_completed()
    if task.status == "CANCELLED":
        raise errors.task_cancelled()
    state_machine.transition(db, task, "CANCELLED", trigger="task.cancel",
                             actor_type=actor_type, actor_id=actor_id, reason=reason)
    task.cancelReason = reason
    audit.emit(db, actor_type=actor_type, actor_id=actor_id, action="task.cancelled",
               object_type="task", object_id=task.id, summary={"reason": reason})
    return task


RETAKE_ALLOWED_STATUSES = {"WAITING_REVIEW", "MANUAL_PROCESSING", "READY_TO_ISSUE"}


def request_retake(db: Session, task: InboundTask, *, shot_codes: list[str],
                   reasons: list[str], comment: str | None,
                   actor_id: str) -> InboundTask:
    """人工退回补拍（需求 §14.2、§5.2）：指定方位照片置 REJECTED，进入新一轮次。"""
    from app.domain.exception import service as exception_service
    from app.domain.image.models import TaskImage

    if task.status not in RETAKE_ALLOWED_STATUSES:
        raise errors.task_status_conflict(f"状态 {task.status} 不允许退回补拍")
    if task.captureRound >= task.maxRetakeRounds:
        raise errors.retake_limit_exceeded()

    for shot in shot_codes:
        (db.query(TaskImage)
         .filter(TaskImage.taskId == task.id, TaskImage.shotCode == shot,
                 TaskImage.isCurrent.is_(True))
         .update({"receiveStatus": "REJECTED", "rejectReasons": reasons,
                  "updatedAt": datetime.now()}, synchronize_session="fetch"))

    state_machine.transition(db, task, "NEED_RETAKE", trigger="review.retake",
                             actor_type="USER", actor_id=actor_id,
                             reason=comment or ",".join(reasons))
    task.captureRound += 1
    task.imagesAccepted = False
    exception_service.record(db, task_id=task.id, exception_type="RETAKE",
                             exception_code="IMAGE_REJECTED", severity="WARNING",
                             description=f"人工退回补拍 {shot_codes}: {comment or reasons}")
    audit.emit(db, actor_type="USER", actor_id=actor_id, action="task.retake",
               object_type="task", object_id=task.id,
               summary={"shotCodes": shot_codes, "reasons": reasons})
    return task


def retry_failed(db: Session, task: InboundTask, *, actor_id: str) -> InboundTask:
    """重试失败阶段（需求 §14.2）。当前支持 OCR 阶段；报告失败经 report/generate 重试。"""
    if task.status != "FAILED":
        raise errors.task_status_conflict("仅 FAILED 状态可重试")
    if task.failedStage != "OCR":
        raise errors.task_status_conflict(
            f"失败阶段 {task.failedStage} 不支持此重试入口")

    state_machine.transition(db, task, "PROCESSING", trigger="task.retry",
                             actor_type="USER", actor_id=actor_id)
    from app.worker.queue import enqueue
    enqueue("ocr", {"taskId": task.id}, db=db)
    audit.emit(db, actor_type="USER", actor_id=actor_id, action="task.retried",
               object_type="task", object_id=task.id,
               summary={"failedStage": task.failedStage})
    return task


def photo_progress(db: Session, task_id: str) -> dict:
    """当前有效照片进度（需求 §8.4-A）。"""
    settings = get_settings()
    current = (db.query(TaskImage)
               .filter(TaskImage.taskId == task_id, TaskImage.isCurrent.is_(True))
               .all())
    accepted_shots = {i.shotCode for i in current if i.receiveStatus in ("UPLOADED", "ACCEPTED")}
    required = settings.required_shot_list
    return {
        "accepted": len(accepted_shots & set(required)),
        "required": len(required),
        "missingShots": sorted(set(required) - accepted_shots),
    }


def list_tasks(db: Session, *, page: int, page_size: int, status: str | None,
               pack_code: str | None, keyword: str | None) -> tuple[list[dict], int]:
    q = db.query(InboundTask)
    if status:
        q = q.filter(InboundTask.status == status)
    if pack_code:
        q = q.filter(InboundTask.confirmedPackCode.like(f"%{pack_code}%"))
    if keyword:
        q = q.filter(or_(InboundTask.id.like(f"%{keyword}%"),
                         InboundTask.robotTaskNo.like(f"%{keyword}%")))
    total = q.count()
    rows = (q.order_by(InboundTask.createdAt.desc())
            .offset((page - 1) * page_size).limit(page_size).all())
    items = [task_to_list_item(db, t) for t in rows]
    return items, total


def task_to_list_item(db: Session, task: InboundTask) -> dict:
    latest_ocr = (db.query(OcrRun).filter_by(taskId=task.id)
                  .order_by(OcrRun.startedAt.desc()).first())
    report = (db.query(Report).filter_by(taskId=task.id)
              .order_by(Report.version.desc()).first())
    return {
        "taskId": task.id,
        "robotTaskNo": task.robotTaskNo,
        "robotCode": task.robotCode,
        "stationCode": task.stationCode,
        "source": task.source,
        "status": task.status,
        "confirmedPackCode": task.confirmedPackCode,
        "captureRound": task.captureRound,
        "photoProgress": photo_progress(db, task.id),
        "ocrStatus": latest_ocr.status if latest_ocr else None,
        "reportNo": report.reportNo if report else None,
        "createdAt": _dt(task.createdAt),
        "updatedAt": _dt(task.updatedAt),
    }


def _dt(value: datetime | None) -> str | None:
    return value.isoformat() if value else None
