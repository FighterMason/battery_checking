"""照片接收校验链与完成上传核验（需求 §13.2/§13.3/§18.1；架构 §4.3）。

纪律：
- 校验顺序固定，任一环节失败不留残留文件；
- complete-upload 以服务端实际存储照片为准，不信请求清单（§13.3）；
- 重复上传按 (taskId, shotCode, captureRound, attemptNo) 幂等。
"""
import hashlib
from datetime import datetime

from sqlalchemy.orm import Session

from app.core import errors
from app.core.config import get_settings
from app.core.ids import new_id
from app.domain.audit import service as audit
from app.domain.exception import service as exception_service
from app.domain.image.models import TaskImage
from app.domain.task import state_machine
from app.domain.task.models import InboundTask
from app.infra import image_ops
from app.infra.storage.base import StorageService

UPLOAD_ALLOWED_STATUSES = {"CAPTURING", "UPLOADING", "NEED_RETAKE"}
EXT_BY_FORMAT = {"JPEG": "jpg", "PNG": "png"}


def _check_status_allows_upload(task: InboundTask) -> None:
    if task.status == "CANCELLED":
        raise errors.task_cancelled()
    if task.status == "REPORT_ISSUED":
        raise errors.task_already_completed()
    if task.status not in UPLOAD_ALLOWED_STATUSES:
        raise errors.task_status_conflict(f"状态 {task.status} 不允许上传照片")


def storage_key_original(task_id: str, image_id: str, fmt: str) -> str:
    return f"originals/{datetime.now():%Y%m}/{task_id}/{image_id}.{EXT_BY_FORMAT[fmt]}"


def storage_key_thumbnail(task_id: str, image_id: str) -> str:
    return f"thumbnails/{datetime.now():%Y%m}/{task_id}/{image_id}.jpg"


def receive_image(
    db: Session,
    storage: StorageService,
    task: InboundTask,
    *,
    actor_type: str,
    actor_id: str,
    robot_code: str | None,
    shot_code: str,
    capture_round: int,
    attempt_no: int,
    captured_at: datetime | None,
    camera_code: str | None,
    sha256_expected: str,
    file_size_expected: int,
    filename: str,
    data: bytes,
) -> tuple[TaskImage, bool]:
    """接收一张照片或补拍版本。返回 (image, duplicated)。

    校验顺序（需求 §18.1）：
    状态 → 设备归属 → 轮次 → 大小/格式 → 解码 → SHA-256 → 分辨率 → 存储 → 缩略图 → 索引
    """
    settings = get_settings()
    _check_status_allows_upload(task)

    if actor_type == "ROBOT" and task.robotCode != robot_code:
        raise errors.permission_denied("设备与任务不匹配")

    if capture_round != task.captureRound:
        raise errors.capture_round_mismatch(task.captureRound, capture_round)

    if len(data) > settings.image_max_size_bytes:
        raise errors.image_too_large(settings.image_max_size_mb)
    if len(data) != file_size_expected:
        raise errors.checksum_mismatch()

    actual_sha = hashlib.sha256(data).hexdigest()
    if actual_sha.lower() != sha256_expected.lower():
        raise errors.checksum_mismatch()

    width, height, fmt = image_ops.decode_image(data, settings.allowed_format_list)
    if width < settings.image_min_width or height < settings.image_min_height:
        raise errors.resolution_too_low(settings.image_min_width, settings.image_min_height)

    # 版本键幂等：同键同摘要返回已有记录；同键不同摘要要求新 attemptNo（需求 §13.2）
    existing = (db.query(TaskImage)
                .filter_by(taskId=task.id, shotCode=shot_code,
                           captureRound=capture_round, attemptNo=attempt_no)
                .first())
    if existing:
        if existing.sha256 == actual_sha:
            return existing, True
        raise errors.image_version_conflict()

    image_id = new_id("IMG")
    original_key = storage_key_original(task.id, image_id, fmt)
    thumb_key = storage_key_thumbnail(task.id, image_id)
    mime = image_ops.MIME_BY_FORMAT[fmt]

    try:
        storage.put(original_key, data, mime)
        storage.put(thumb_key, image_ops.make_thumbnail(data, fmt), "image/jpeg")
    except Exception:
        raise errors.image_storage_failed()

    image = TaskImage(
        id=image_id, taskId=task.id, shotCode=shot_code,
        captureRound=capture_round, attemptNo=attempt_no,
        cameraCode=camera_code, capturedAt=captured_at,
        originalFileName=filename, storageKey=original_key, thumbnailKey=thumb_key,
        mimeType=mime, fileSize=len(data), sha256=actual_sha,
        width=width, height=height,
        qualityStatus="NOT_CHECKED", receiveStatus="UPLOADED", isCurrent=True,
    )
    db.add(image)
    try:
        db.flush()
    except Exception:
        # 数据库失败补偿删除对象，避免孤儿文件（需求 §16.2）
        storage.delete(original_key)
        storage.delete(thumb_key)
        raise

    # 同方位旧版本让位（原图保留，需求 §5.2-2）
    (db.query(TaskImage)
     .filter(TaskImage.taskId == task.id, TaskImage.shotCode == shot_code,
             TaskImage.id != image.id, TaskImage.isCurrent.is_(True))
     .update({"isCurrent": False, "receiveStatus": "SUPERSEDED",
              "updatedAt": datetime.now()}, synchronize_session="fetch"))

    if task.status in ("CAPTURING", "NEED_RETAKE"):
        state_machine.transition(db, task, "UPLOADING", trigger="image.uploaded",
                                 actor_type=actor_type, actor_id=actor_id)

    audit.emit(db, actor_type=actor_type, actor_id=actor_id, action="image.uploaded",
               object_type="image", object_id=image.id,
               summary={"taskId": task.id, "shotCode": shot_code,
                        "captureRound": capture_round, "attemptNo": attempt_no})
    return image, False


def complete_upload(
    db: Session,
    task: InboundTask,
    *,
    capture_round: int,
    actor_type: str,
    actor_id: str,
    robot_code: str | None = None,
) -> dict:
    """完成上传核验。以服务端实际存储为准（需求 §13.3）。

    重复提交（已验收后）返回当前状态摘要，不重复启动 OCR（AC-REL-05）。
    """
    settings = get_settings()

    if actor_type == "ROBOT" and task.robotCode != robot_code:
        raise errors.permission_denied("设备与任务不匹配")

    # 已验收及后续状态：幂等返回当前状态，不再触发 OCR
    if task.imagesAccepted and task.status not in UPLOAD_ALLOWED_STATUSES:
        return _accepted_summary(db, task)

    _check_status_allows_upload(task)
    if capture_round != task.captureRound:
        raise errors.capture_round_mismatch(task.captureRound, capture_round)

    current_images = (db.query(TaskImage)
                      .filter(TaskImage.taskId == task.id, TaskImage.isCurrent.is_(True))
                      .all())
    valid = {i.shotCode: i for i in current_images
             if i.receiveStatus in ("UPLOADED", "ACCEPTED")}
    required = settings.required_shot_list
    missing = sorted(set(required) - set(valid))
    retake = [{"shotCode": i.shotCode, "reasons": i.rejectReasons or ["IMAGE_REJECTED"]}
              for i in current_images if i.receiveStatus == "REJECTED"]

    if missing or retake:
        if task.captureRound >= task.maxRetakeRounds:
            # 超过最大补拍轮次：转人工，不无限补拍（需求 §5.2-3）
            state_machine.transition(db, task, "MANUAL_PROCESSING",
                                     trigger="complete-upload.retake-limit",
                                     actor_type="SYSTEM",
                                     reason=f"超过最大补拍轮次 {task.maxRetakeRounds}")
            exception_service.record(
                db, task_id=task.id, exception_type="RETAKE",
                exception_code="RETAKE_LIMIT_EXCEEDED", severity="ERROR",
                description=f"超过最大补拍轮次，缺失方位: {missing}")
            return {"taskId": task.id, "status": task.status,
                    "captureFinished": False, "imagesAccepted": False,
                    "missingShots": missing, "retakeShots": retake,
                    "maxRetakeRounds": task.maxRetakeRounds}

        state_machine.transition(db, task, "NEED_RETAKE",
                                 trigger="complete-upload.check-failed",
                                 actor_type="SYSTEM",
                                 reason=f"缺失方位: {missing}" if missing else "存在不合格照片")
        task.captureRound += 1
        exception_service.record(
            db, task_id=task.id, exception_type="RETAKE",
            exception_code="REQUIRED_SHOTS_MISSING" if missing else "IMAGE_REJECTED",
            description=f"缺失方位: {missing}" if missing else "存在不合格照片")
        return {"taskId": task.id, "status": "NEED_RETAKE",
                "captureFinished": False, "imagesAccepted": False,
                "missingShots": missing, "retakeShots": retake,
                "nextCaptureRound": task.captureRound,
                "maxRetakeRounds": task.maxRetakeRounds}

    # 核验通过
    now = datetime.now()
    for img in valid.values():
        img.receiveStatus = "ACCEPTED"
        img.updatedAt = now
    task.imagesAccepted = True
    state_machine.transition(db, task, "IMAGES_ACCEPTED",
                             trigger="complete-upload.accepted",
                             actor_type=actor_type, actor_id=actor_id)
    audit.emit(db, actor_type=actor_type, actor_id=actor_id,
               action="task.images-accepted", object_type="task", object_id=task.id)

    result = {"taskId": task.id, "status": "IMAGES_ACCEPTED",
              "captureFinished": True, "imagesAccepted": True,
              "acceptedImageIds": sorted(i.id for i in valid.values()),
              "missingShots": [], "retakeShots": []}

    # OCR 异步执行，不在请求线程计算（架构 §3.3 纪律三）；
    # 内联模式下复用本会话，保证未提交数据可见
    from app.worker.queue import enqueue
    enqueue("ocr", {"taskId": task.id}, db=db)

    return result


def _accepted_summary(db: Session, task: InboundTask) -> dict:
    accepted_ids = [i.id for i in db.query(TaskImage)
                    .filter(TaskImage.taskId == task.id, TaskImage.isCurrent.is_(True),
                            TaskImage.receiveStatus == "ACCEPTED")
                    .order_by(TaskImage.shotCode).all()]
    return {"taskId": task.id, "status": task.status if task.status != "UPLOADING"
            else "IMAGES_ACCEPTED",
            "captureFinished": True, "imagesAccepted": True,
            "acceptedImageIds": accepted_ids,
            "missingShots": [], "retakeShots": []}


def list_task_images(db: Session, task_id: str) -> dict:
    """当前有效照片 + 历史版本（需求 §8.4-B）。"""
    images = (db.query(TaskImage).filter_by(taskId=task_id)
              .order_by(TaskImage.shotCode, TaskImage.captureRound,
                        TaskImage.attemptNo).all())
    current, history = [], []
    for img in images:
        item = image_to_dict(img)
        (current if img.isCurrent else history).append(item)
    return {"current": current, "history": history}


def image_to_dict(img: TaskImage) -> dict:
    return {
        "imageId": img.id, "taskId": img.taskId, "shotCode": img.shotCode,
        "captureRound": img.captureRound, "attemptNo": img.attemptNo,
        "capturedAt": img.capturedAt.isoformat() if img.capturedAt else None,
        "originalFileName": img.originalFileName,
        "mimeType": img.mimeType, "fileSize": img.fileSize,
        "sha256": img.sha256, "width": img.width, "height": img.height,
        "qualityStatus": img.qualityStatus, "receiveStatus": img.receiveStatus,
        "isCurrent": img.isCurrent, "rejectReasons": img.rejectReasons or [],
    }
