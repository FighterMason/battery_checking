"""报告快照（需求 §9.3；架构 §4.5）。

报告取值只来自确认值；快照记录生成时的任务数据版本，签发时比对防止 stale。
"""
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.domain.image.models import TaskImage
from app.domain.ocr.models import NameplateField
from app.domain.ocr.validation import FIELD_ORDER
from app.domain.robot_device.models import RobotDevice
from app.domain.task.models import InboundTask


def build_snapshot(db: Session, task: InboundTask) -> dict:
    settings = get_settings()
    fields = (db.query(NameplateField).filter_by(taskId=task.id).all())
    fields.sort(key=lambda f: FIELD_ORDER.get(f.fieldCode, 999))

    robot = (db.query(RobotDevice).filter_by(robotCode=task.robotCode).first()
             if task.robotCode else None)

    images = (db.query(TaskImage)
              .filter(TaskImage.taskId == task.id, TaskImage.isCurrent.is_(True),
                      TaskImage.receiveStatus == "ACCEPTED").all())
    shot_order = {s: i for i, s in enumerate(settings.required_shot_list)}
    images.sort(key=lambda i: shot_order.get(i.shotCode, 999))

    def dt(v):
        return v.isoformat() if v else None

    return {
        "dataVersion": task.version,
        "templateCode": settings.template_code,
        "templateVersion": settings.template_version,
        "task": {
            "taskId": task.id, "robotTaskNo": task.robotTaskNo,
            "robotCode": task.robotCode,
            "robotName": robot.name if robot else None,
            "stationCode": task.stationCode, "source": task.source,
            "createdAt": dt(task.createdAt),
            "reviewedAt": dt(task.reviewedAt),
        },
        "fields": [{
            "fieldCode": f.fieldCode, "fieldName": f.fieldName,
            "confirmedValue": f.confirmedValue, "unit": f.unit,
            "valueSource": f.valueSource,
            "corrected": f.valueSource == "CORRECTED",
        } for f in fields],
        "images": [{
            "shotCode": i.shotCode, "imageId": i.id,
            "capturedAt": dt(i.capturedAt), "storageKey": i.storageKey,
        } for i in images],
        "review": {
            "appearanceNote": task.appearanceNote,
            "reviewComment": task.reviewComment,
        },
    }
