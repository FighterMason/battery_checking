"""机器人设备服务（需求 §6.8、§13.7/§13.8）。"""
import secrets
from datetime import datetime

from sqlalchemy.orm import Session

from app.core import errors
from app.core.config import get_settings
from app.core.ids import new_id
from app.core.security import hash_password
from app.domain.robot_device.models import RobotDevice


def create_robot(db: Session, *, robot_code: str, name: str, station_code: str) -> tuple[RobotDevice, str]:
    """新增机器人。设备明文凭证仅在创建时返回一次（需求 §8.9）。"""
    if db.query(RobotDevice).filter_by(robotCode=robot_code).first():
        raise errors.BizError("ROBOT_CODE_EXISTS", "机器人编号已存在", 409)
    secret = secrets.token_urlsafe(24)
    token = f"{robot_code}.{secret}"
    robot = RobotDevice(id=new_id("RBT"), robotCode=robot_code, name=name,
                        stationCode=station_code, credentialHash=hash_password(secret))
    db.add(robot)
    db.flush()
    return robot, token


def rotate_token(db: Session, robot: RobotDevice) -> str:
    secret = secrets.token_urlsafe(24)
    robot.credentialHash = hash_password(secret)
    robot.updatedAt = datetime.now()
    db.flush()
    return f"{robot.robotCode}.{secret}"


def heartbeat(db: Session, robot: RobotDevice, payload: dict) -> None:
    robot.lastHeartbeatAt = datetime.now()
    robot.softwareVersion = payload.get("softwareVersion")
    robot.interfaceVersion = payload.get("interfaceVersion")
    robot.deviceStatus = payload.get("deviceStatus")
    robot.currentRobotTaskNo = payload.get("currentRobotTaskNo")
    db.flush()


def is_online(robot: RobotDevice) -> bool:
    """心跳超时判断（需求 §17.2：超过间隔的配置倍数未上报视为离线）。"""
    settings = get_settings()
    if robot.lastHeartbeatAt is None:
        return False
    threshold = settings.heartbeat_interval_seconds * settings.heartbeat_offline_multiplier
    last = robot.lastHeartbeatAt
    now = datetime.now(last.tzinfo) if last.tzinfo else datetime.now()
    return (now - last).total_seconds() <= threshold


def robot_config(robot: RobotDevice) -> dict:
    settings = get_settings()
    return {
        "robotCode": robot.robotCode,
        "stationCode": robot.stationCode,
        "requiredShots": settings.required_shot_list,
        "allowedFormats": settings.allowed_format_list,
        "maxImageSizeMb": settings.image_max_size_mb,
        "maxRetakeRounds": settings.max_retake_rounds,
        "statusPollIntervalSeconds": 5,
        "heartbeatIntervalSeconds": settings.heartbeat_interval_seconds,
        "interfaceVersion": "1.0",
    }
