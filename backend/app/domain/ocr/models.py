"""OCR 批次表 ocr_run、铭牌字段表 nameplate_field、字段修改记录表 field_change_log
（需求 §10.6/§10.7/§10.8）。"""
from datetime import datetime

from sqlalchemy import (Boolean, DateTime, Float, Index, Integer, String)
from sqlalchemy.orm import Mapped, mapped_column

from app.infra.db import Base


class OcrRun(Base):
    __tablename__ = "ocr_run"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    taskId: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    imageId: Mapped[str | None] = mapped_column(String(32))
    engineCode: Mapped[str] = mapped_column(String(32), nullable=False)
    engineVersion: Mapped[str | None] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="RUNNING")
    rawText: Mapped[str | None] = mapped_column(String(8192))
    confidence: Mapped[float | None] = mapped_column(Float)
    durationMs: Mapped[int | None] = mapped_column(Integer)
    errorCode: Mapped[str | None] = mapped_column(String(64))
    errorMessage: Mapped[str | None] = mapped_column(String(512))
    retryCount: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    startedAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.now)
    finishedAt: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    createdAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.now)


class NameplateField(Base):
    __tablename__ = "nameplate_field"
    __table_args__ = (
        Index("uq_field_task_code", "taskId", "fieldCode", unique=True),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    taskId: Mapped[str] = mapped_column(String(32), nullable=False)
    ocrRunId: Mapped[str | None] = mapped_column(String(32))
    fieldCode: Mapped[str] = mapped_column(String(64), nullable=False)
    fieldName: Mapped[str] = mapped_column(String(64), nullable=False)
    rawValue: Mapped[str | None] = mapped_column(String(512))       # OCR 原值，只读
    confirmedValue: Mapped[str | None] = mapped_column(String(512))
    confidence: Mapped[float | None] = mapped_column(Float)
    unit: Mapped[str | None] = mapped_column(String(32))
    valueSource: Mapped[str] = mapped_column(String(16), nullable=False, default="OCR")
    validationStatus: Mapped[str] = mapped_column(String(16), nullable=False, default="MISSING")
    validationMessage: Mapped[str | None] = mapped_column(String(512))
    isRequired: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    modifiedBy: Mapped[str | None] = mapped_column(String(32))
    modifiedAt: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    modifyReason: Mapped[str | None] = mapped_column(String(512))
    createdAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.now)
    updatedAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.now,
                                                onupdate=datetime.now)


class FieldChangeLog(Base):
    __tablename__ = "field_change_log"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    taskId: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    fieldCode: Mapped[str] = mapped_column(String(64), nullable=False)
    oldValue: Mapped[str | None] = mapped_column(String(512))
    newValue: Mapped[str | None] = mapped_column(String(512))
    modifyReason: Mapped[str | None] = mapped_column(String(512))
    modifiedBy: Mapped[str | None] = mapped_column(String(32))
    createdAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.now)
