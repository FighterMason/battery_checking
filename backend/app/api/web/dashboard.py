"""工作台统计（需求 §6.2/§8.2）：统计口径与列表筛选一致。"""
from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.envelope import ok
from app.core.permission import Actor, get_current_user
from app.domain.exception.models import TaskException
from app.domain.robot_device import service as robot_service
from app.domain.robot_device.models import RobotDevice
from app.domain.task import service as task_service
from app.domain.task.models import InboundTask
from app.infra.db import get_db

router = APIRouter(tags=["Task"])


@router.get("/dashboard/summary")
def summary(actor: Actor = Depends(get_current_user), db: Session = Depends(get_db)):
    today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

    def count(status_list: list[str], since: datetime | None = None) -> int:
        q = db.query(InboundTask).filter(InboundTask.status.in_(status_list))
        if since:
            q = q.filter(InboundTask.createdAt >= since)
        return q.count()

    issued_today = (db.query(InboundTask)
                    .filter(InboundTask.status == "REPORT_ISSUED",
                            InboundTask.completedAt >= today_start).count())
    open_exceptions = (db.query(TaskException)
                       .filter(TaskException.status.in_(["OPEN", "PROCESSING"])).count())
    recent = (db.query(InboundTask)
              .order_by(InboundTask.createdAt.desc()).limit(8).all())
    robots = db.query(RobotDevice).all()
    # 全部任务按状态分布（工作台可视化；键为 11 态状态码）
    distribution = dict(
        db.query(InboundTask.status, func.count())
        .group_by(InboundTask.status).all())

    return ok({
        "todayTasks": count(["CAPTURING", "UPLOADING", "NEED_RETAKE", "IMAGES_ACCEPTED",
                             "PROCESSING", "WAITING_REVIEW", "MANUAL_PROCESSING",
                             "READY_TO_ISSUE", "REPORT_ISSUED", "FAILED", "CANCELLED"],
                            since=today_start),
        "needRetake": count(["NEED_RETAKE"]),
        "waitingReview": count(["WAITING_REVIEW", "MANUAL_PROCESSING"]),
        "openExceptions": open_exceptions,
        "issuedToday": issued_today,
        "statusDistribution": distribution,
        "recentTasks": [task_service.task_to_list_item(db, t) for t in recent],
        "robots": [{
            "robotCode": r.robotCode, "name": r.name, "stationCode": r.stationCode,
            "online": robot_service.is_online(r),
            "deviceStatus": r.deviceStatus,
            "lastHeartbeatAt": r.lastHeartbeatAt.isoformat() if r.lastHeartbeatAt else None,
        } for r in robots],
    })
