"""异常中心（需求 §6.7、§8.8）：统一登记、认领、关闭、筛选。"""
from datetime import datetime

from sqlalchemy.orm import Session

from app.core import errors
from app.core.ids import new_id
from app.domain.exception.models import TaskException


def record(
    db: Session,
    *,
    task_id: str,
    exception_type: str,
    exception_code: str,
    severity: str = "WARNING",
    description: str | None = None,
    related_image_id: str | None = None,
    related_ocr_run_id: str | None = None,
    related_report_id: str | None = None,
) -> TaskException:
    exc = TaskException(
        id=new_id("EXC"), taskId=task_id, exceptionType=exception_type,
        exceptionCode=exception_code, severity=severity, description=description,
        relatedImageId=related_image_id, relatedOcrRunId=related_ocr_run_id,
        relatedReportId=related_report_id,
    )
    db.add(exc)
    db.flush()
    return exc


def get_or_404(db: Session, exception_id: str) -> TaskException:
    exc = db.get(TaskException, exception_id)
    if exc is None:
        raise errors.resource_not_found("异常不存在")
    return exc


def list_exceptions(db: Session, *, page: int, page_size: int,
                    status: str | None, task_id: str | None,
                    exception_type: str | None) -> tuple[list[TaskException], int]:
    q = db.query(TaskException)
    if status:
        q = q.filter(TaskException.status == status)
    if task_id:
        q = q.filter(TaskException.taskId == task_id)
    if exception_type:
        q = q.filter(TaskException.exceptionType == exception_type)
    total = q.count()
    rows = (q.order_by(TaskException.createdAt.desc())
            .offset((page - 1) * page_size).limit(page_size).all())
    return rows, total


def claim(db: Session, exc: TaskException, *, actor_id: str) -> TaskException:
    if exc.status not in ("OPEN",):
        raise errors.BizError("EXCEPTION_STATUS_CONFLICT",
                              f"异常状态 {exc.status} 不允许认领", 409)
    exc.status = "PROCESSING"
    exc.assigneeId = actor_id
    db.flush()
    return exc


def close(db: Session, exc: TaskException, *, resolution: str,
          actor_id: str) -> TaskException:
    if exc.status in ("RESOLVED", "CLOSED"):
        raise errors.BizError("EXCEPTION_STATUS_CONFLICT",
                              "异常已关闭", 409)
    exc.status = "CLOSED"
    exc.resolution = resolution
    exc.assigneeId = exc.assigneeId or actor_id
    exc.closedAt = datetime.now()
    db.flush()
    return exc


def auto_close(db: Session, *, task_id: str, exception_type: str,
               resolution: str) -> None:
    """技术异常重试成功后自动关闭（需求 §8.8：保留关闭原因"重试成功"）。"""
    rows = (db.query(TaskException)
            .filter(TaskException.taskId == task_id,
                    TaskException.exceptionType == exception_type,
                    TaskException.status.in_(["OPEN", "PROCESSING"]))
            .all())
    for exc in rows:
        exc.status = "CLOSED"
        exc.resolution = resolution
        exc.closedAt = datetime.now()
    if rows:
        db.flush()


def to_dict(exc: TaskException) -> dict:
    return {
        "exceptionId": exc.id, "taskId": exc.taskId,
        "exceptionType": exc.exceptionType, "exceptionCode": exc.exceptionCode,
        "severity": exc.severity, "description": exc.description,
        "status": exc.status, "assigneeId": exc.assigneeId,
        "resolution": exc.resolution,
        "createdAt": exc.createdAt.isoformat(),
        "closedAt": exc.closedAt.isoformat() if exc.closedAt else None,
    }
