"""幂等中间件逻辑（需求 §12.6、架构 §3.3 纪律二）。

统一入口 ``execute()``：所有声明幂等的接口经此执行，业务代码不各自实现。
- 同 actor + key + method + path 且请求摘要一致 → 返回首次处理结果
- 摘要不同 → IDEMPOTENCY_KEY_CONFLICT
- 首次请求处理中 → REQUEST_IN_PROGRESS
"""
import hashlib
import json
from typing import Any, Callable

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import errors
from app.core.envelope import ok
from app.domain.audit.models import IdempotencyRecord


def _request_hash(payload: Any) -> str:
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def execute(
    db: Session,
    *,
    actor_id: str,
    key: str | None,
    method: str,
    path: str,
    payload: Any,
    handler: Callable[[], tuple[int, dict]],
) -> tuple[int, dict]:
    """执行幂等保护。handler 返回 (http_status, data)，成功响应统一包 envelope。

    key 为空时直接执行（契约未要求幂等的调用方）。
    """
    if not key:
        status, data = handler()
        return status, ok(data) if status < 400 else data

    req_hash = _request_hash(payload)
    record = IdempotencyRecord(
        key=key, actorId=actor_id, method=method, path=path,
        requestHash=req_hash, state="IN_PROGRESS",
    )
    db.add(record)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        existing = (db.query(IdempotencyRecord)
                    .filter_by(actorId=actor_id, key=key, method=method, path=path)
                    .first())
        if existing is None:
            raise errors.request_in_progress()
        if existing.requestHash != req_hash:
            raise errors.idempotency_key_conflict()
        if existing.state == "IN_PROGRESS":
            raise errors.request_in_progress()
        return existing.responseStatus, existing.responseBody

    status, data = handler()
    body = ok(data) if status < 400 else data
    record.state = "COMPLETED"
    record.responseStatus = status
    record.responseBody = body
    db.flush()
    return status, body
