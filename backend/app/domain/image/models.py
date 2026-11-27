"""照片表 task_image + 照片检查表 image_check_result（需求 §10.4/§10.5）。"""
from datetime import datetime

from sqlalchemy import (JSON, Boolean, DateTime, Float, Index, Integer, String)
from sqlalchemy.orm import Mapped, mapped_column

from app.infra.db import Base


class TaskImage(Base):
    __tablename__ = "task_image"
    __table_args__ = (
        Index("uq_image_version", "taskId", "shotCode", "captureRound", "attemptNo",
              unique=True),
        Index("ix_image_dedup", "taskId", "shotCode", "sha256"),
        Index("ix_image_current", "taskId", "isCurrent"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    taskId: Mapped[str] = mapped_column(String(32), nullable=False)
    shotCode: Mapped[str] = mapped_column(String(16), nullable=False)
    captureRound: Mapped[int] = mapped_column(Integer, nullable=False)
    attemptNo: Mapped[int] = mapped_column(Integer, nullable=False)
    cameraCode: Mapped[str | None] = mapped_column(String(64))
    capturedAt: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    originalFileName: Mapped[str] = mapped_column(String(256), nullable=False)
    storageKey: Mapped[str] = mapped_column(String(512), nullable=False)
    thumbnailKey: Mapped[str | None] = mapped_column(String(512))
    mimeType: Mapped[str] = mapped_column(String(64), nullable=False)
    fileSize: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    qualityStatus: Mapped[str] = mapped_column(String(16), nullable=False, default="NOT_CHECKED")
    receiveStatus: Mapped[str] = mapped_column(String(16), nullable=False, default="UPLOADED")
    isCurrent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    rejectReasons: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    createdAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.now)
    updatedAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.now,
                                                onupdate=datetime.now)


class ImageCheckResult(Base):
    __tablename__ = "image_check_result"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    imageId: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    checkType: Mapped[str] = mapped_column(String(32), nullable=False)
    result: Mapped[str] = mapped_column(String(16), nullable=False)  # PASSED/FAILED/NOT_CHECKED
    score: Mapped[float | None] = mapped_column(Float)
    message: Mapped[str | None] = mapped_column(String(512))
    checkerVersion: Mapped[str | None] = mapped_column(String(32))
    createdAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.now)
