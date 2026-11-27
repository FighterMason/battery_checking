"""初始建表：13 张业务表（需求 §10）。

以 SQLAlchemy metadata 为唯一模型来源，避免手写 DDL 与模型漂移。
后续表结构变更必须新增迁移脚本并同步架构文档 §6.1。

Revision ID: 0001_initial
Revises:
Create Date: 2026-11-27
"""
from alembic import op

from app.infra.db import Base, register_models

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    register_models()
    Base.metadata.create_all(op.get_bind())


def downgrade() -> None:
    register_models()
    Base.metadata.drop_all(op.get_bind())
