"""审计日志表 audit_log + 幂等请求表 idempotency_record（需求 §10.12/§10.13）。"""
from datetime import datetime

from sqlalchemy import JSON, DateTime, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.ids import new_id
from app.infra.db import Base


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    actorType: Mapped[str] = mapped_column(String(16), nullable=False)   # USER/ROBOT/SYSTEM
    actorId: Mapped[str | None] = mapped_column(String(32))
    action: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    objectType: Mapped[str | None] = mapped_column(String(32))
    objectId: Mapped[str | None] = mapped_column(String(64))
    result: Mapped[str] = mapped_column(String(16), nullable=False, default="SUCCESS")
    sourceIp: Mapped[str | None] = mapped_column(String(64))
    requestId: Mapped[str | None] = mapped_column(String(40), index=True)
    summary: Mapped[dict | None] = mapped_column(JSON)  # 摘要，敏感信息在写入前脱敏
    createdAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.now)


class IdempotencyRecord(Base):
    __tablename__ = "idempotency_record"
    __table_args__ = (
        Index("uq_idem", "actorId", "key", "method", "path", unique=True),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True,
                                    default=lambda: new_id("IDM"))
    key: Mapped[str] = mapped_column(String(128), nullable=False)
    actorId: Mapped[str] = mapped_column(String(64), nullable=False)
    method: Mapped[str] = mapped_column(String(8), nullable=False)
    path: Mapped[str] = mapped_column(String(256), nullable=False)
    requestHash: Mapped[str] = mapped_column(String(64), nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False, default="IN_PROGRESS")
    responseStatus: Mapped[int | None] = mapped_column(Integer)
    responseBody: Mapped[dict | None] = mapped_column(JSON)
    createdAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.now)
