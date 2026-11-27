"""机器人心跳与采集配置（需求 §13.7/§13.8）。"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.schemas import HeartbeatRequest
from app.core import errors
from app.core.envelope import ok
from app.core.permission import Actor, get_current_robot
from app.domain.robot_device import service as robot_service
from app.infra.db import get_db

router = APIRouter(prefix="/robot", tags=["Robot"])


@router.post("/heartbeat")
def heartbeat(payload: HeartbeatRequest, actor: Actor = Depends(get_current_robot),
              db: Session = Depends(get_db)):
    if payload.robotCode != actor.robot.robotCode:
        raise errors.permission_denied("robotCode 与凭证绑定设备不一致")
    robot_service.heartbeat(db, actor.robot, payload.model_dump(mode="json"))
    return ok({"receivedAt": actor.robot.lastHeartbeatAt.isoformat()})


@router.get("/config")
def get_config(robotCode: str = Query(...),
               actor: Actor = Depends(get_current_robot),
               db: Session = Depends(get_db)):
    if robotCode != actor.robot.robotCode:
        raise errors.permission_denied("robotCode 与凭证绑定设备不一致")
    return ok(robot_service.robot_config(actor.robot))
