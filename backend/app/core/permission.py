"""FastAPI 依赖：双通道认证 + 角色权限（服务端强制，需求 §AUTH-04、§3.2）。"""
from dataclasses import dataclass

from fastapi import Depends, Header
from sqlalchemy.orm import Session

from app.core.errors import permission_denied, robot_disabled, unauthenticated
from app.core.security import decode_user_token, split_robot_token, verify_password
from app.domain.robot_device.models import RobotDevice
from app.domain.user.models import SysUser
from app.infra.db import get_db


@dataclass
class Actor:
    """请求操作者上下文：用户或机器人设备。"""
    actor_type: str          # USER | ROBOT
    actor_id: str
    role_codes: list[str]
    user: SysUser | None = None
    robot: RobotDevice | None = None

    @property
    def is_admin(self) -> bool:
        return "ADMIN" in self.role_codes


def _extract_bearer(authorization: str | None) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise unauthenticated()
    return authorization[7:].strip()


def get_current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> Actor:
    token = _extract_bearer(authorization)
    payload = decode_user_token(token)
    user = db.get(SysUser, payload["sub"])
    if user is None or user.status != "ENABLED":
        raise unauthenticated("账户不存在或已停用")
    return Actor(actor_type="USER", actor_id=user.id,
                 role_codes=list(user.roleCodes or []), user=user)


def get_current_robot(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> Actor:
    token = _extract_bearer(authorization)
    robot_code, secret = split_robot_token(token)
    robot = db.query(RobotDevice).filter(RobotDevice.robotCode == robot_code).first()
    if robot is None or not verify_password(secret, robot.credentialHash):
        raise unauthenticated("设备凭证无效")
    if robot.status != "ENABLED":
        raise robot_disabled()
    return Actor(actor_type="ROBOT", actor_id=robot.id,
                 role_codes=["ROBOT"], robot=robot)


def require_roles(*roles: str):
    """按需求 §3.2 权限矩阵在服务端逐接口校验角色。"""
    def checker(actor: Actor = Depends(get_current_user)) -> Actor:
        if not set(actor.role_codes) & set(roles):
            raise permission_denied()
        return actor
    return checker
