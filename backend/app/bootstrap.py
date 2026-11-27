"""初始化引导：基础用户、机器人、工位（需求 §20）。

供 scripts/init_demo.py 与测试共用，保证初始化口径唯一。
"""
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.ids import new_id
from app.core.security import hash_password
from app.domain.robot_device.models import RobotDevice
from app.domain.robot_device.service import create_robot
from app.domain.user.models import SysUser

INIT_USERS = [
    ("admin", "系统管理员", ["ADMIN"]),
    ("operator", "现场操作员", ["OPERATOR"]),
    ("reviewer", "报告审核员", ["REVIEWER"]),
    ("viewer", "查询用户", ["VIEWER"]),
]


def init_base_data(db: Session) -> dict:
    """幂等初始化。返回创建结果摘要（含机器人明文凭证，仅首次返回）。"""
    settings = get_settings()
    created_users = []
    for username, display, roles in INIT_USERS:
        if db.query(SysUser).filter_by(username=username).first():
            continue
        db.add(SysUser(
            id=new_id("U"), username=username,
            passwordHash=hash_password(settings.admin_initial_password),
            displayName=display, roleCodes=roles, status="ENABLED",
        ))
        created_users.append(username)

    robot_token = None
    robot = db.query(RobotDevice).filter_by(robotCode="ROBOT-01").first()
    if robot is None:
        robot, robot_token = create_robot(db, robot_code="ROBOT-01",
                                          name="入库识别机器人 01",
                                          station_code="STATION-01")
    db.flush()
    return {
        "users": created_users,
        "robotCode": robot.robotCode,
        "robotToken": robot_token,  # None 表示已存在，未重新生成
    }
