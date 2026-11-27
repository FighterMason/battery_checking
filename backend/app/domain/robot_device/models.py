"""机器人设备表 robot_device（需求 §10.2）。"""
from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.infra.db import Base


class RobotDevice(Base):
    __tablename__ = "robot_device"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    robotCode: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    stationCode: Mapped[str] = mapped_column(String(64), nullable=False)
    credentialHash: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="ENABLED")
    interfaceVersion: Mapped[str | None] = mapped_column(String(16))
    softwareVersion: Mapped[str | None] = mapped_column(String(32))
    deviceStatus: Mapped[str | None] = mapped_column(String(16))
    currentRobotTaskNo: Mapped[str | None] = mapped_column(String(64))
    lastHeartbeatAt: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lastTaskId: Mapped[str | None] = mapped_column(String(32))
    createdAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.now)
    updatedAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.now,
                                                onupdate=datetime.now)
