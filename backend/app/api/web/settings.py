"""机器人与系统参数配置接口（需求 §14.6、§8.9）。仅 ADMIN。"""
from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.orm import Session

from app.api.schemas import RobotCreateRequest
from app.core import errors
from app.core.config import get_settings
from app.core.envelope import ok
from app.core.permission import Actor, require_roles
from app.domain.audit import service as audit
from app.domain.ocr.adapters.base import OcrError, OcrResult, get_adapter
from app.domain.ocr.validation import FIELD_DEFS, FIELD_DEF_MAP, validate_value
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


# ---------------- OCR 测试台 ----------------

def _mask_key(key: str) -> str | None:
    if not key:
        return None
    return key[:6] + "****" + key[-4:] if len(key) > 12 else "****"


@router.get("/ocr")
def get_ocr_config(actor: Actor = Depends(require_roles("ADMIN"))):
    """OCR 引擎配置视图。密钥来自环境变量，接口永不返回明文。"""
    s = get_settings()
    return ok({
        "engine": s.ocr_engine,
        "baseUrl": s.qwen_base_url,
        "model": s.qwen_vl_model,
        "apiKeyMasked": _mask_key(s.qwen_api_key),
        "apiKeyConfigured": bool(s.qwen_api_key),
        "timeoutSeconds": s.ocr_timeout_seconds,
        "maxRetry": s.ocr_max_retry,
    })


@router.post("/ocr/test")
async def test_ocr(file: UploadFile = File(...),
                   apiKey: str | None = Form(None),
                   model: str | None = Form(None),
                   actor: Actor = Depends(require_roles("ADMIN")),
                   db: Session = Depends(get_db)):
    """OCR 测试台：试运行识别，不产生任务/字段等业务数据（仅审计事件）。

    apiKey/model 为单次测试临时覆盖，不持久化、不回显；长期使用请配置环境变量。
    """
    s = get_settings()
    data = await file.read()
    if len(data) > s.image_max_size_bytes:
        raise errors.image_too_large(s.image_max_size_mb)
    if (file.content_type or "").lower() not in ("image/jpeg", "image/png"):
        raise errors.unsupported_image_type()
    try:
        import io

        from PIL import Image
        Image.open(io.BytesIO(data)).verify()
    except Exception:
        raise errors.image_file_corrupted() from None

    if s.ocr_engine.upper() == "QWEN_VL":
        from app.domain.ocr.adapters.qwen_vl import QwenVlOcrAdapter
        adapter = QwenVlOcrAdapter(api_key=(apiKey or "").strip() or None,
                                   model=(model or "").strip() or None)
    else:
        adapter = get_adapter()  # MOCK 等其他引擎按当前配置原样测试

    try:
        result: OcrResult = adapter.recognize(data, [f.code for f in FIELD_DEFS])
    except OcrError as exc:
        audit.emit(db, actor_type="USER", actor_id=actor.actor_id,
                   action="settings.ocr-test", object_type="settings", object_id="ocr",
                   summary={"engine": adapter.engine_code, "outcome": "ERROR",
                            "error": str(exc)[:200]})
        raise errors.BizError("OCR_SERVICE_UNAVAILABLE", f"OCR 引擎调用失败：{exc}",
                              503, True) from exc

    fields = []
    for f in result.fields:
        status, message = validate_value(f.fieldCode, f.rawValue)
        fdef = FIELD_DEF_MAP.get(f.fieldCode)
        fields.append({
            "fieldCode": f.fieldCode,
            "fieldName": fdef.name if fdef else f.fieldCode,
            "rawValue": f.rawValue,
            "confidence": f.confidence,
            "validationStatus": status,
            "validationMessage": message,
        })
    audit.emit(db, actor_type="USER", actor_id=actor.actor_id,
               action="settings.ocr-test", object_type="settings", object_id="ocr",
               summary={"engine": result.engineCode, "outcome": result.status,
                        "durationMs": result.durationMs,
                        "fieldCount": len(result.fields),
                        "keyOverridden": bool(apiKey)})
    return ok({
        "status": result.status,
        "engineCode": result.engineCode,
        "engineVersion": result.engineVersion,
        "durationMs": result.durationMs,
        "rawText": result.rawText,
        "fields": fields,
        "errorCode": result.errorCode,
        "errorMessage": result.errorMessage,
    })
