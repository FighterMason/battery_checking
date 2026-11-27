"""异常表 task_exception（需求 §10.10）。"""
from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.infra.db import Base


class TaskException(Base):
    __tablename__ = "task_exception"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    taskId: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    exceptionType: Mapped[str] = mapped_column(String(32), nullable=False)  # 缺图/补拍/OCR失败/编码重复/报告失败...
    exceptionCode: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="WARNING")
    description: Mapped[str | None] = mapped_column(String(1024))
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="OPEN")
    assigneeId: Mapped[str | None] = mapped_column(String(32))
    resolution: Mapped[str | None] = mapped_column(String(1024))
    relatedImageId: Mapped[str | None] = mapped_column(String(32))
    relatedOcrRunId: Mapped[str | None] = mapped_column(String(32))
    relatedReportId: Mapped[str | None] = mapped_column(String(32))
    createdAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.now)
    closedAt: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
