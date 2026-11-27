"""OCR 编排（需求 §5.3、§19；架构 §4.4）。

Worker 调用入口 execute_ocr()：独立会话，失败按上限重试，超限转人工。
- 失败批次不清空历史成功批次；重新识别生成新 ocrRunId；
- 已人工确认的字段不被新批次覆盖（§19.3）。
"""
from datetime import datetime

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.ids import new_id
from app.domain.audit import service as audit
from app.domain.exception import service as exception_service
from app.domain.image.models import TaskImage
from app.domain.ocr.adapters.base import OcrError, get_adapter
from app.domain.ocr.models import NameplateField, OcrRun
from app.domain.ocr.validation import FIELD_DEFS, validate_value
from app.domain.task import state_machine
from app.domain.task.models import InboundTask
from app.infra.db import SessionLocal
from app.infra.storage.base import get_storage


def execute_ocr(task_id: str, retry_count: int = 0) -> None:
    """OCR 后台任务入口（Worker 线程调用，自带会话与事务）。"""
    db = SessionLocal()
    try:
        execute_ocr_in_session(db, task_id, retry_count)
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def execute_ocr_in_session(db: Session, task_id: str, retry_count: int = 0) -> None:
    """在给定会话中执行 OCR（内联/测试模式复用调用方事务）。"""
    settings = get_settings()
    task = db.get(InboundTask, task_id)
    if task is None or task.status not in ("IMAGES_ACCEPTED", "PROCESSING"):
        return  # 状态已变化（取消/人工介入），放弃本次执行

    if task.status == "IMAGES_ACCEPTED":
        state_machine.transition(db, task, "PROCESSING", trigger="ocr.start",
                                 actor_type="SYSTEM")

    adapter = get_adapter()
    run = OcrRun(id=new_id("OCR"), taskId=task.id, engineCode=adapter.engine_code,
                 status="RUNNING", retryCount=retry_count)
    db.add(run)
    db.flush()

    nameplate = (db.query(TaskImage)
                 .filter_by(taskId=task.id, shotCode="NAMEPLATE", isCurrent=True)
                 .first())
    if nameplate is None:
        run.status = "FAILED"
        run.errorCode = "NAMEPLATE_NOT_FOUND"
        run.finishedAt = datetime.now()
        exception_service.record(db, task_id=task.id, exception_type="OCR",
                                 exception_code="NAMEPLATE_NOT_FOUND", severity="ERROR",
                                 description="未找到当前有效铭牌照片")
        state_machine.transition(db, task, "MANUAL_PROCESSING", trigger="ocr.no-nameplate",
                                 actor_type="SYSTEM")
        return

    run.imageId = nameplate.id
    try:
        result = adapter.recognize(get_storage().get(nameplate.storageKey),
                                   [f.code for f in FIELD_DEFS])
    except (OcrError, Exception) as exc:  # noqa: BLE001 — 引擎异常统一按可重试失败处理
        run.status = "FAILED"
        run.errorCode = getattr(exc, "errorCode", "OCR_SERVICE_UNAVAILABLE")
        run.errorMessage = str(exc)[:500]
        run.finishedAt = datetime.now()
        if retry_count < settings.ocr_max_retry:
            from app.worker.queue import enqueue
            enqueue("ocr", {"taskId": task.id, "retry": retry_count + 1}, db=db)
        else:
            exception_service.record(db, task_id=task.id, exception_type="OCR",
                                     exception_code="OCR_SERVICE_UNAVAILABLE",
                                     severity="ERROR",
                                     description=f"OCR 重试 {retry_count} 次后仍失败: {exc}",
                                     related_ocr_run_id=run.id)
            state_machine.transition(db, task, "FAILED", trigger="ocr.failed",
                                     actor_type="SYSTEM", failed_stage="OCR",
                                     reason=str(exc)[:200])
        return

    run.status = result.status
    run.engineVersion = result.engineVersion
    run.rawText = result.rawText
    run.confidence = result.confidence
    run.durationMs = result.durationMs
    run.finishedAt = datetime.now()

    if not result.fields:
        exception_service.record(db, task_id=task.id, exception_type="OCR",
                                 exception_code="OCR_NO_RESULT", severity="WARNING",
                                 description="OCR 无有效识别结果，转人工录入",
                                 related_ocr_run_id=run.id)
        state_machine.transition(db, task, "MANUAL_PROCESSING",
                                 trigger="ocr.no-result", actor_type="SYSTEM")
        return

    _persist_fields(db, task, run, result.fields)
    # 技术异常重试成功自动关闭（需求 §8.8）
    exception_service.auto_close(db, task_id=task.id, exception_type="OCR",
                                 resolution="重试成功")
    audit.emit(db, actor_type="SYSTEM", actor_id=None, action="ocr.executed",
               object_type="task", object_id=task.id,
               summary={"ocrRunId": run.id, "engineCode": run.engineCode,
                        "durationMs": run.durationMs})
    state_machine.transition(db, task, "WAITING_REVIEW", trigger="ocr.completed",
                             actor_type="SYSTEM")


def _persist_fields(db: Session, task: InboundTask, run: OcrRun, ocr_fields) -> None:
    by_code = {f.fieldCode: f for f in ocr_fields}
    for fdef in FIELD_DEFS:
        ocr_field = by_code.get(fdef.code)
        raw_value = ocr_field.rawValue if ocr_field else None
        confidence = ocr_field.confidence if ocr_field else None

        field = (db.query(NameplateField)
                 .filter_by(taskId=task.id, fieldCode=fdef.code).first())
        if field is None:
            field = NameplateField(id=new_id("FLD"), taskId=task.id, fieldCode=fdef.code,
                                   fieldName=fdef.name, isRequired=fdef.required,
                                   valueSource="OCR")
            db.add(field)
        # OCR 原值更新为新批次结果；已人工确认值不自动覆盖（需求 §19.3）
        field.ocrRunId = run.id
        field.rawValue = raw_value
        field.confidence = confidence
        status, message = validate_value(fdef.code, raw_value)
        field.validationStatus = status
        field.validationMessage = message

        # 编码重复预警（需求 §OCR-08：只预警不禁止）
        if fdef.code == "packCode" and raw_value:
            duplicated = (db.query(InboundTask)
                          .filter(InboundTask.confirmedPackCode == raw_value,
                                  InboundTask.id != task.id).first())
            if duplicated:
                field.validationStatus = "WARNING"
                field.validationMessage = f"编码已存在于任务 {duplicated.id}"
                exception_service.record(
                    db, task_id=task.id, exception_type="DUPLICATE_PACK_CODE",
                    exception_code="DUPLICATE_PACK_CODE", severity="WARNING",
                    description=f"电池包编码 {raw_value} 已存在于任务 {duplicated.id}")
    db.flush()


def latest_ocr_run(db: Session, task_id: str) -> OcrRun | None:
    return (db.query(OcrRun).filter_by(taskId=task_id)
            .order_by(OcrRun.startedAt.desc()).first())
