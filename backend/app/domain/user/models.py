"""用户表 sys_user（需求 §10.1）。"""
from datetime import datetime

from sqlalchemy import JSON, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.infra.db import Base


class SysUser(Base):
    __tablename__ = "sys_user"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    passwordHash: Mapped[str] = mapped_column(String(128), nullable=False)
    displayName: Mapped[str] = mapped_column(String(64), nullable=False)
    roleCodes: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="ENABLED")
    lastLoginAt: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    createdAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.now)
    updatedAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.now,
                                                onupdate=datetime.now)
