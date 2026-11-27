"""复核服务（需求 §6.5、§8.4-C；架构 §4.4 留痕纪律）。

- OCR 原值任何路径只读；
- 确认值修改必写 field_change_log，且与 OCR 原值不一致时必须填写修改原因；
- 暂存/确认均递增任务数据版本，支撑签发时 REPORT_DATA_STALE 检测（AC-RPT-01）。
"""
from datetime import datetime

from sqlalchemy.orm import Session

from app.core import errors
from app.core.ids import new_id
from app.domain.audit import service as audit
from app.domain.exception import service as exception_service
from app.domain.ocr.models import FieldChangeLog, NameplateField
from app.domain.ocr.validation import FIELD_DEFS, FIELD_ORDER, validate_value
from app.domain.task import state_machine
from app.domain.task.models import InboundTask

# 暂存允许的状态：READY_TO_ISSUE 下允许修改字段后重新生成草稿（需求 §RPT-04）
REVIEW_ALLOWED_STATUSES = {"WAITING_REVIEW", "MANUAL_PROCESSING", "READY_TO_ISSUE"}
CONFIRM_ALLOWED_STATUSES = {"WAITING_REVIEW", "MANUAL_PROCESSING"}


def list_fields(db: Session, task: InboundTask) -> dict:
    fields = (db.query(NameplateField).filter_by(taskId=task.id).all())
    fields.sort(key=lambda f: FIELD_ORDER.get(f.fieldCode, 999))

    # 编码重复预警及历史任务链接（需求 §OCR-08）
    pack_field = next((f for f in fields if f.fieldCode == "packCode"), None)
    pack_value = (pack_field.confirmedValue or pack_field.rawValue) if pack_field else None
    history = []
    if pack_value:
        history = [{"taskId": t.id, "status": t.status}
                   for t in db.query(InboundTask)
                   .filter(InboundTask.confirmedPackCode == pack_value,
                           InboundTask.id != task.id)
                   .order_by(InboundTask.createdAt.desc()).limit(10).all()]

    # 24 位国标编码解析（GB/T 34014；结构不符为 None，前端据此提示）
    from app.domain.ocr.packcode import parse_pack_code

    return {
        "taskId": task.id,
        "taskStatus": task.status,
        "appearanceNote": task.appearanceNote,
        "reviewComment": task.reviewComment,
        "duplicatePackCode": {"value": pack_value, "historyTasks": history} if history else None,
        "packCodeParsed": parse_pack_code(pack_value),
        "fields": [field_to_dict(f) for f in fields],
    }


def field_to_dict(f: NameplateField) -> dict:
    return {
        "fieldCode": f.fieldCode, "fieldName": f.fieldName,
        "rawValue": f.rawValue, "confirmedValue": f.confirmedValue,
        "confidence": f.confidence, "unit": f.unit,
        "valueSource": f.valueSource, "validationStatus": f.validationStatus,
        "validationMessage": f.validationMessage, "isRequired": f.isRequired,
        "modifiedBy": f.modifiedBy,
        "modifiedAt": f.modifiedAt.isoformat() if f.modifiedAt else None,
        "modifyReason": f.modifyReason,
    }


def save_review(db: Session, task: InboundTask, *, fields_input: list[dict],
                appearance_note: str | None, review_comment: str | None,
                actor_id: str) -> None:
    """暂存复核内容（PUT /review 与 confirm-review 共用）。"""
    if task.status not in REVIEW_ALLOWED_STATUSES:
        raise errors.task_status_conflict(f"状态 {task.status} 不允许复核操作")

    changed = False
    for item in fields_input:
        code = item["fieldCode"]
        new_value = (item.get("confirmedValue") or "").strip() or None
        reason = item.get("modifyReason")

        field = (db.query(NameplateField)
                 .filter_by(taskId=task.id, fieldCode=code).first())
        if field is None:
            # 人工兜底：OCR 未产出的字段允许手工补录（需求 §5.3）
            fdef = next((d for d in FIELD_DEFS if d.code == code), None)
            if fdef is None:
                raise errors.validation_error(f"未知字段: {code}")
            field = NameplateField(id=new_id("FLD"), taskId=task.id, fieldCode=code,
                                   fieldName=fdef.name, isRequired=fdef.required,
                                   valueSource="MANUAL")
            db.add(field)
            db.flush()

        if new_value == field.confirmedValue:
            continue

        # 与 OCR 原值不一致时必须填写修改原因（需求 §OCR-06、§8.4-C）
        if new_value != (field.rawValue or None) and not reason:
            raise errors.field_validation_failed(
                f"字段 {code} 修改后与原值不一致，必须填写修改原因",
                {"fieldCode": code})

        db.add(FieldChangeLog(id=new_id("CHG"), taskId=task.id, fieldCode=code,
                              oldValue=field.confirmedValue, newValue=new_value,
                              modifyReason=reason, modifiedBy=actor_id))
        field.confirmedValue = new_value
        field.modifiedBy = actor_id
        field.modifiedAt = datetime.now()
        field.modifyReason = reason
        field.valueSource = ("OCR" if new_value == (field.rawValue or None)
                             else "MANUAL" if not field.rawValue else "CORRECTED")
        status, message = validate_value(code, new_value)
        field.validationStatus = status
        field.validationMessage = message
        changed = True

    if appearance_note is not None:
        task.appearanceNote = appearance_note
    if review_comment is not None:
        task.reviewComment = review_comment

    if changed:
        task.version += 1  # 数据版本递增：签发时据此检测快照过期
        task.updatedAt = datetime.now()
    db.flush()


def confirm_review(db: Session, task: InboundTask, *, fields_input: list[dict],
                   appearance_note: str | None, review_comment: str | None,
                   actor_id: str) -> dict:
    """确认复核：校验必填 → 锁确认值 → READY_TO_ISSUE → 生成草稿报告。"""
    if task.status not in CONFIRM_ALLOWED_STATUSES:
        raise errors.task_status_conflict(f"状态 {task.status} 不允许确认复核")
    save_review(db, task, fields_input=fields_input,
                appearance_note=appearance_note, review_comment=review_comment,
                actor_id=actor_id)

    fields = db.query(NameplateField).filter_by(taskId=task.id).all()
    missing = [f.fieldCode for f in fields
               if f.isRequired and not (f.confirmedValue or "").strip()]
    if missing:
        raise errors.required_field_missing(missing)
    invalid = [f.fieldCode for f in fields if f.validationStatus == "INVALID"]
    if invalid:
        raise errors.field_validation_failed("存在校验未通过字段", {"fields": invalid})

    pack_field = next((f for f in fields if f.fieldCode == "packCode"), None)
    task.confirmedPackCode = pack_field.confirmedValue if pack_field else None
    task.reviewedAt = datetime.now()

    state_machine.transition(db, task, "READY_TO_ISSUE", trigger="review.confirmed",
                             actor_type="USER", actor_id=actor_id)
    audit.emit(db, actor_type="USER", actor_id=actor_id, action="review.confirmed",
               object_type="task", object_id=task.id,
               summary={"confirmedPackCode": task.confirmedPackCode})

    # 草稿 PDF 同步生成（需求 §17.1）；失败不阻塞复核结论，可重试（AC-EXC-08）
    report_summary = {"reportId": None, "reportNo": None, "reportStatus": None}
    try:
        from app.domain.report import service as report_service
        report = report_service.generate_draft(db, task, actor_id=actor_id)
        report_summary = {"reportId": report.id, "reportNo": report.reportNo,
                          "reportStatus": report.status}
    except Exception as exc:  # noqa: BLE001
        exception_service.record(db, task_id=task.id, exception_type="REPORT",
                                 exception_code="REPORT_GENERATION_FAILED",
                                 severity="ERROR",
                                 description=f"草稿报告生成失败: {exc}")

    return {"taskId": task.id, "status": task.status, **report_summary}
