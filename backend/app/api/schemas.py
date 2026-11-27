"""请求模型：与 docs/api/ OpenAPI 契约逐字段对齐（契约先行，§5.3）。"""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

ShotCode = Literal["TOP", "BOTTOM", "FRONT", "REAR", "LEFT", "RIGHT", "NAMEPLATE"]
TaskStatus = Literal["CAPTURING", "UPLOADING", "NEED_RETAKE", "IMAGES_ACCEPTED",
                     "PROCESSING", "WAITING_REVIEW", "MANUAL_PROCESSING",
                     "READY_TO_ISSUE", "REPORT_ISSUED", "FAILED", "CANCELLED"]


class LoginRequest(BaseModel):
    username: str
    password: str


class RobotTaskCreateRequest(BaseModel):
    robotTaskNo: str = Field(min_length=1, max_length=64)
    robotCode: str
    stationCode: str
    startedAt: datetime
    interfaceVersion: str
    requiredShots: list[ShotCode] | None = None


class CompleteUploadImageItem(BaseModel):
    imageId: str
    shotCode: ShotCode
    attemptNo: int = Field(ge=1)
    sha256: str


class CompleteUploadRequest(BaseModel):
    captureRound: int = Field(ge=1)
    images: list[CompleteUploadImageItem]


class CancelRequest(BaseModel):
    reasonCode: str | None = None
    reason: str = Field(min_length=1)


class HeartbeatRequest(BaseModel):
    robotCode: str
    stationCode: str
    timestamp: datetime
    softwareVersion: str
    interfaceVersion: str
    currentRobotTaskNo: str | None = None
    deviceStatus: Literal["IDLE", "WORKING", "DEGRADED", "ERROR"]
    pendingUploadCount: int = Field(ge=0, default=0)


class ManualTaskCreateRequest(BaseModel):
    stationCode: str
    remark: str | None = None


class ReviewFieldInput(BaseModel):
    fieldCode: str
    confirmedValue: str | None = None
    modifyReason: str | None = None


class ReviewSubmitRequest(BaseModel):
    fields: list[ReviewFieldInput]
    appearanceNote: str | None = None
    reviewComment: str | None = None


class IssueRequest(BaseModel):
    comment: str | None = None


class RetakeRequest(BaseModel):
    shotCodes: list[ShotCode] = Field(min_length=1)
    reasons: list[str] = Field(min_length=1)
    comment: str | None = None


class RejectRequest(BaseModel):
    targetStatus: Literal["WAITING_REVIEW", "NEED_RETAKE"]
    reason: str = Field(min_length=1)


class VoidRequest(BaseModel):
    reason: str = Field(min_length=1)


class ReviseRequest(BaseModel):
    reason: str = Field(min_length=1)


class ChangePasswordRequest(BaseModel):
    oldPassword: str
    newPassword: str = Field(min_length=8)


class ExceptionCloseRequest(BaseModel):
    resolution: str = Field(min_length=1)


class RobotCreateRequest(BaseModel):
    robotCode: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=64)
    stationCode: str = Field(min_length=1, max_length=64)
