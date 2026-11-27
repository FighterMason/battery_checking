"""入库任务表 inbound_task + 状态流转表 task_status_log（需求 §10.3/§10.11）。"""
from datetime import datetime

from sqlalchemy import (JSON, Boolean, DateTime, Index, Integer, String, text)
from sqlalchemy.orm import Mapped, mapped_column

from app.infra.db import Base


class InboundTask(Base):
    __tablename__ = "inbound_task"
    __table_args__ = (
        # 机器人编号+机器人任务号唯一（两者均非空，需求 §10.3）
        # 注意：PG 对未加引号的标识符折叠为小写，WHERE 子句中 camelCase 列必须显式加双引号
        Index(
            "uq_task_robot_taskno", "robotCode", "robotTaskNo", unique=True,
            sqlite_where=text('"robotCode" IS NOT NULL AND "robotTaskNo" IS NOT NULL'),
            postgresql_where=text('"robotCode" IS NOT NULL AND "robotTaskNo" IS NOT NULL'),
        ),
        Index("ix_task_status", "status"),
        Index("ix_task_created", "createdAt"),
        Index("ix_task_pack_code", "confirmedPackCode"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    robotTaskNo: Mapped[str | None] = mapped_column(String(64))
    robotCode: Mapped[str | None] = mapped_column(String(64))
    stationCode: Mapped[str] = mapped_column(String(64), nullable=False)
    source: Mapped[str] = mapped_column(String(16), nullable=False, default="ROBOT")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="CAPTURING")
    previousStatus: Mapped[str | None] = mapped_column(String(24))
    failedStage: Mapped[str | None] = mapped_column(String(24))
    confirmedPackCode: Mapped[str | None] = mapped_column(String(128))
    captureRound: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    maxRetakeRounds: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    imagesAccepted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    cancelReason: Mapped[str | None] = mapped_column(String(256))
    remark: Mapped[str | None] = mapped_column(String(512))
    appearanceNote: Mapped[str | None] = mapped_column(String(1024))
    reviewComment: Mapped[str | None] = mapped_column(String(1024))
    reviewedAt: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completedAt: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dataSource: Mapped[str] = mapped_column(String(16), nullable=False, default="REAL")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)  # 乐观锁
    createdAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.now)
    updatedAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.now,
                                                onupdate=datetime.now)


class TaskStatusLog(Base):
    __tablename__ = "task_status_log"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    taskId: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    fromStatus: Mapped[str | None] = mapped_column(String(24))
    toStatus: Mapped[str] = mapped_column(String(24), nullable=False)
    trigger: Mapped[str] = mapped_column(String(64), nullable=False)
    actorType: Mapped[str] = mapped_column(String(16), nullable=False)   # USER/ROBOT/SYSTEM
    actorId: Mapped[str | None] = mapped_column(String(32))
    reason: Mapped[str | None] = mapped_column(String(512))
    requestId: Mapped[str | None] = mapped_column(String(40))
    createdAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.now)
