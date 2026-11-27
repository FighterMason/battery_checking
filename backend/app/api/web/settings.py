"""机器人与系统参数配置接口（需求 §14.6、§8.9）。仅 ADMIN。"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.schemas import RobotCreateRequest
from app.core import errors
from app.core.config import get_settings
from app.core.envelope import ok
from app.core.permission import Actor, require_roles
from app.domain.audit import service as audit
from app.domain.robot_device import service as robot_service
from app.domain.robot_device.models import RobotDevice
from app.infra.db import get_db

router = APIRouter(prefix="/settings", tags=["Config"])


def _robot_dict(r: RobotDevice) -> dict:
    return {
        "robotId": r.id, "robotCode": r.robotCode, "name": r.name,
        "stationCode": r.stationCode, "status": r.status,
        "online": robot_service.is_online(r), "deviceStatus": r.deviceStatus,
        "softwareVersion": r.softwareVersion,
        "interfaceVersion": r.interfaceVersion,
        "currentRobotTaskNo": r.currentRobotTaskNo,
        "lastHeartbeatAt": r.lastHeartbeatAt.isoformat() if r.lastHeartbeatAt else None,
        "lastTaskId": r.lastTaskId,
    }


@router.get("/robots")
def list_robots(actor: Actor = Depends(require_roles("ADMIN")),
                db: Session = Depends(get_db)):
    robots = db.query(RobotDevice).order_by(RobotDevice.createdAt).all()
    return ok([_robot_dict(r) for r in robots])


@router.post("/robots", status_code=201)
def create_robot(payload: RobotCreateRequest,
                 actor: Actor = Depends(require_roles("ADMIN")),
                 db: Session = Depends(get_db)):
    robot, token = robot_service.create_robot(
        db, robot_code=payload.robotCode, name=payload.name,
        station_code=payload.stationCode)
    audit.emit(db, actor_type="USER", actor_id=actor.actor_id,
               action="robot.created", object_type="robot", object_id=robot.id,
               summary={"robotCode": robot.robotCode})
    # 明文凭证仅本次返回（需求 §8.9）
    return ok({**_robot_dict(robot), "deviceToken": token})


@router.post("/robots/{robot_id}/actions/rotate-token")
def rotate_token(robot_id: str, actor: Actor = Depends(require_roles("ADMIN")),
                 db: Session = Depends(get_db)):
    robot = db.get(RobotDevice, robot_id)
    if robot is None:
        raise errors.resource_not_found("机器人不存在")
    token = robot_service.rotate_token(db, robot)
    audit.emit(db, actor_type="USER", actor_id=actor.actor_id,
               action="robot.token-rotated", object_type="robot", object_id=robot.id)
    return ok({"robotId": robot.id, "deviceToken": token})


@router.get("/system")
def get_system_config(actor: Actor = Depends(require_roles("ADMIN"))):
    """系统参数只读视图（运行参数来自环境变量；页面化修改为 P1）。"""
    s = get_settings()
    return ok({
        "appEnv": s.app_env,
        "imageMaxSizeMb": s.image_max_size_mb,
        "imageAllowedFormats": s.allowed_format_list,
        "requiredShots": s.required_shot_list,
        "maxRetakeRounds": s.max_retake_rounds,
        "ocrEngine": s.ocr_engine,
        "ocrMaxRetry": s.ocr_max_retry,
        "pageSizeDefault": s.page_size_default,
        "pageSizeMax": s.page_size_max,
        "heartbeatIntervalSeconds": s.heartbeat_interval_seconds,
        "templateCode": s.template_code,
        "templateVersion": s.template_version,
    })
