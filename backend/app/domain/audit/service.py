"""审计写入（需求 §16.3；架构 §4.6）。

阶段一为同步写入实现；events.emit 即事件接缝，后续可平滑替换为异步事件总线。
写入前必须脱敏：不得包含密码、令牌、Authorization 头、物理路径。
"""
from sqlalchemy.orm import Session

from app.core.envelope import get_request_id
from app.core.ids import new_id
from app.domain.audit.models import AuditLog

FORBIDDEN_KEYS = {"password", "token", "authorization", "secret", "credentialHash", "storageKey"}


def _sanitize(summary: dict | None) -> dict | None:
    if not summary:
        return summary
    return {k: ("***" if k in FORBIDDEN_KEYS else v) for k, v in summary.items()}


def emit(
    db: Session,
    *,
    actor_type: str,
    actor_id: str | None,
    action: str,
    object_type: str | None = None,
    object_id: str | None = None,
    result: str = "SUCCESS",
    source_ip: str | None = None,
    summary: dict | None = None,
) -> None:
    db.add(AuditLog(
        id=new_id("AUD"), actorType=actor_type, actorId=actor_id, action=action,
        objectType=object_type, objectId=object_id, result=result,
        sourceIp=source_ip, requestId=get_request_id(), summary=_sanitize(summary),
    ))
    db.flush()
