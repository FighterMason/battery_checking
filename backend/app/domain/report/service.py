"""报告服务（需求 §6.6、§14.5；架构 §4.5 快照与签发锁定）。"""
import hashlib
from datetime import datetime

from sqlalchemy.orm import Session

from app.core import errors
from app.core.ids import new_id
from app.domain.audit import service as audit
from app.domain.report import renderer, snapshot as snapshot_mod
from app.domain.report.models import Report
from app.domain.task import state_machine
from app.domain.task.models import InboundTask
from app.infra.storage.base import get_storage


def generate_draft(db: Session, task: InboundTask, *, actor_id: str) -> Report:
    """生成/重新生成草稿报告。签发后不可再生成（需求 §RPT-04）。"""
    if task.status != "READY_TO_ISSUE":
        raise errors.task_status_conflict("仅 READY_TO_ISSUE 状态可生成草稿报告")

    report = (db.query(Report).filter_by(taskId=task.id)
              .order_by(Report.version.desc()).first())
    if report and report.status == "ISSUED":
        raise errors.report_already_issued()
    if report and report.status == "VOID":
        raise errors.report_status_conflict("报告已作废，请走修订流程")
    if report is None:
        from app.core.config import get_settings
        settings = get_settings()
        report = Report(id=new_id("RPTID"), reportNo=new_id("RPT"), taskId=task.id,
                        version=1, status="DRAFT",
                        templateCode=settings.template_code,
                        templateVersion=settings.template_version)
        db.add(report)
        db.flush()

    snap = snapshot_mod.build_snapshot(db, task)
    storage = get_storage()
    pdf = renderer.render_pdf(snap, report_no=report.reportNo, version=report.version,
                              status="DRAFT", load_image=storage.get,
                              generated_at=datetime.now())
    key = f"reports/{datetime.now():%Y%m}/{task.id}/{report.reportNo}_v{report.version}.pdf"
    storage.put(key, pdf, "application/pdf")

    report.storageKey = key
    report.sha256 = hashlib.sha256(pdf).hexdigest()
    report.snapshotJson = snap
    report.dataVersion = snap["dataVersion"]
    report.generatedBy = actor_id
    report.generatedAt = datetime.now()
    db.flush()
    audit.emit(db, actor_type="USER", actor_id=actor_id, action="report.generated",
               object_type="report", object_id=report.id,
               summary={"reportNo": report.reportNo, "version": report.version})
    return report


def issue(db: Session, report: Report, *, actor_id: str, comment: str | None) -> Report:
    """签发：锁快照、锁文件、锁状态，一个事务完成（需求 §14.5）。

    修订版（previousReportId 非空）允许在任务 REPORT_ISSUED 状态下签发。
    """
    if report.status == "ISSUED":
        raise errors.report_already_issued()
    if report.status != "DRAFT":
        raise errors.report_status_conflict()

    task = db.get(InboundTask, report.taskId)
    allowed_task_status = ({"READY_TO_ISSUE", "REPORT_ISSUED"}
                           if report.previousReportId else {"READY_TO_ISSUE"})
    if task is None or task.status not in allowed_task_status:
        raise errors.task_status_conflict("关联任务状态不允许签发")
    if report.dataVersion != task.version:
        raise errors.report_data_stale()

    now = datetime.now()
    report.status = "ISSUED"
    report.issuedBy = actor_id
    report.issuedAt = now
    task.completedAt = now
    if task.status == "READY_TO_ISSUE":
        state_machine.transition(db, task, "REPORT_ISSUED", trigger="report.issued",
                                 actor_type="USER", actor_id=actor_id, reason=comment)
    audit.emit(db, actor_type="USER", actor_id=actor_id, action="report.issued",
               object_type="report", object_id=report.id,
               summary={"reportNo": report.reportNo, "comment": comment})
    return report


def reject(db: Session, report: Report, *, target_status: str, reason: str,
           actor_id: str) -> Report:
    """审核退回（需求 §5.4）：草稿退回 WAITING_REVIEW 或 NEED_RETAKE。"""
    if report.status != "DRAFT":
        raise errors.report_status_conflict("仅草稿可退回")
    task = db.get(InboundTask, report.taskId)
    if task is None or task.status != "READY_TO_ISSUE":
        raise errors.task_status_conflict("关联任务不在待签发状态")

    state_machine.transition(db, task, target_status, trigger="report.rejected",
                             actor_type="USER", actor_id=actor_id, reason=reason)
    audit.emit(db, actor_type="USER", actor_id=actor_id, action="report.rejected",
               object_type="report", object_id=report.id,
               summary={"targetStatus": target_status, "reason": reason})
    return report


def void(db: Session, report: Report, *, reason: str, actor_id: str) -> Report:
    """作废（需求 §5.4）：不删除，保留原因和原文件。"""
    if report.status == "VOID":
        raise errors.report_status_conflict("报告已作废")
    report.status = "VOID"
    report.voidBy = actor_id
    report.voidAt = datetime.now()
    report.voidReason = reason
    db.flush()
    audit.emit(db, actor_type="USER", actor_id=actor_id, action="report.voided",
               object_type="report", object_id=report.id, summary={"reason": reason})
    return report


def revise(db: Session, report: Report, *, reason: str, actor_id: str) -> Report:
    """创建修订版（需求 §RPT-07）：新建 version+1 草稿，记录修订原因。"""
    if report.status != "ISSUED":
        raise errors.report_status_conflict("仅已签发报告可修订")

    task = db.get(InboundTask, report.taskId)
    from app.core.config import get_settings
    settings = get_settings()
    new_report = Report(id=new_id("RPTID"), reportNo=report.reportNo,
                        taskId=report.taskId, version=report.version + 1,
                        status="DRAFT",
                        templateCode=settings.template_code,
                        templateVersion=settings.template_version,
                        previousReportId=report.id, revisionReason=reason)
    db.add(new_report)
    db.flush()

    # 用当前确认数据生成新快照与 PDF（复用草稿生成逻辑的快照部分）
    snap = snapshot_mod.build_snapshot(db, task)
    storage = get_storage()
    pdf = renderer.render_pdf(snap, report_no=new_report.reportNo,
                              version=new_report.version, status="DRAFT",
                              load_image=storage.get, generated_at=datetime.now())
    import hashlib as _hashlib
    key = (f"reports/{datetime.now():%Y%m}/{task.id}/"
           f"{new_report.reportNo}_v{new_report.version}.pdf")
    storage.put(key, pdf, "application/pdf")
    new_report.storageKey = key
    new_report.sha256 = _hashlib.sha256(pdf).hexdigest()
    new_report.snapshotJson = snap
    new_report.dataVersion = snap["dataVersion"]
    new_report.generatedBy = actor_id
    new_report.generatedAt = datetime.now()
    db.flush()
    audit.emit(db, actor_type="USER", actor_id=actor_id, action="report.revised",
               object_type="report", object_id=new_report.id,
               summary={"previousReportId": report.id, "reason": reason})
    return new_report


def get_latest_report(db: Session, task_id: str) -> Report | None:
    return (db.query(Report).filter_by(taskId=task_id)
            .order_by(Report.version.desc()).first())


def report_to_dict(report: Report, *, with_snapshot: bool = False) -> dict:
    data = {
        "reportId": report.id, "reportNo": report.reportNo, "taskId": report.taskId,
        "version": report.version, "status": report.status,
        "templateCode": report.templateCode, "templateVersion": report.templateVersion,
        "sha256": report.sha256,
        "generatedBy": report.generatedBy,
        "generatedAt": report.generatedAt.isoformat() if report.generatedAt else None,
        "issuedBy": report.issuedBy,
        "issuedAt": report.issuedAt.isoformat() if report.issuedAt else None,
    }
    if with_snapshot:
        data["snapshot"] = report.snapshotJson
    return data
