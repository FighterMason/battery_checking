"""任务状态机（需求 §2.3/§5；架构 §3.3 纪律一）。

一切任务状态流转的唯一入口。非法迁移抛 TASK_STATUS_CONFLICT；
每次流转写 task_status_log 并递增乐观锁版本。
"""
from datetime import datetime

from sqlalchemy.orm import Session

from app.core import errors
from app.core.envelope import get_request_id
from app.core.ids import new_id
from app.domain.task.models import InboundTask, TaskStatusLog

# 合法迁移表（含需求 §5 各流程路径）
TRANSITIONS: dict[str, set[str]] = {
    "CAPTURING":         {"UPLOADING", "CANCELLED"},
    "UPLOADING":         {"NEED_RETAKE", "IMAGES_ACCEPTED", "CANCELLED"},
    # NEED_RETAKE 自流转：补拍轮内再次完成上传仍缺照片时保持待补拍并递增轮次（需求 §5.2-3）
    "NEED_RETAKE":       {"NEED_RETAKE", "UPLOADING", "MANUAL_PROCESSING", "CANCELLED"},
    "IMAGES_ACCEPTED":   {"PROCESSING"},
    "PROCESSING":        {"WAITING_REVIEW", "MANUAL_PROCESSING", "FAILED"},
    "FAILED":            {"PROCESSING", "MANUAL_PROCESSING", "CANCELLED"},
    "WAITING_REVIEW":    {"READY_TO_ISSUE", "NEED_RETAKE", "PROCESSING", "MANUAL_PROCESSING", "CANCELLED"},
    "MANUAL_PROCESSING": {"READY_TO_ISSUE", "WAITING_REVIEW", "PROCESSING", "NEED_RETAKE", "CANCELLED"},
    "READY_TO_ISSUE":    {"REPORT_ISSUED", "WAITING_REVIEW", "NEED_RETAKE", "CANCELLED"},
    "REPORT_ISSUED":     set(),  # 吸收态（需求 §16.2：已签发不可回退）
    "CANCELLED":         set(),
}

TERMINAL_STATES = {"REPORT_ISSUED", "CANCELLED"}


def can_transition(from_status: str, to_status: str) -> bool:
    return to_status in TRANSITIONS.get(from_status, set())


def transition(
    db: Session,
    task: InboundTask,
    to_status: str,
    *,
    trigger: str,
    actor_type: str,
    actor_id: str | None = None,
    reason: str | None = None,
    failed_stage: str | None = None,
) -> InboundTask:
    """执行状态流转。FAILED 时记录 previousStatus/failedStage 供重试恢复（需求 §10.3）。"""
    if not can_transition(task.status, to_status):
        raise errors.task_status_conflict(
            f"任务状态 {task.status} 不允许流转到 {to_status}")

    from_status = task.status
    if to_status == "FAILED":
        task.previousStatus = from_status
        task.failedStage = failed_stage
    task.status = to_status
    task.version += 1
    task.updatedAt = datetime.now()

    db.add(TaskStatusLog(
        id=new_id("LOG"), taskId=task.id, fromStatus=from_status, toStatus=to_status,
        trigger=trigger, actorType=actor_type, actorId=actor_id,
        reason=reason, requestId=get_request_id(),
    ))
    db.flush()
    return task
