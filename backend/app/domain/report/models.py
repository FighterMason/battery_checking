"""报告表 report（需求 §10.9）。"""
from datetime import datetime

from sqlalchemy import JSON, DateTime, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.infra.db import Base


class Report(Base):
    __tablename__ = "report"
    __table_args__ = (
        Index("uq_report_no_version", "reportNo", "version", unique=True),
        Index("ix_report_task", "taskId"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    reportNo: Mapped[str] = mapped_column(String(32), nullable=False)
    taskId: Mapped[str] = mapped_column(String(32), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="DRAFT")
    templateCode: Mapped[str] = mapped_column(String(32), nullable=False)
    templateVersion: Mapped[str] = mapped_column(String(16), nullable=False)
    storageKey: Mapped[str | None] = mapped_column(String(512))
    sha256: Mapped[str | None] = mapped_column(String(64))
    snapshotJson: Mapped[dict | None] = mapped_column(JSON)
    dataVersion: Mapped[int | None] = mapped_column(Integer)  # 快照对应的任务数据版本
    generatedBy: Mapped[str | None] = mapped_column(String(32))
    generatedAt: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    issuedBy: Mapped[str | None] = mapped_column(String(32))
    issuedAt: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    voidBy: Mapped[str | None] = mapped_column(String(32))
    voidAt: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    voidReason: Mapped[str | None] = mapped_column(String(512))
    previousReportId: Mapped[str | None] = mapped_column(String(32))
    revisionReason: Mapped[str | None] = mapped_column(String(512))
    createdAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.now)
    updatedAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.now,
                                                onupdate=datetime.now)
