"""启动恢复扫描（需求 §17.1/AC-REL-08；架构 §4.7）。

应用重启后：
- RUNNING 状态的 OCR 批次视为中断，标记 FAILED；
- IMAGES_ACCEPTED / PROCESSING 状态任务重新入队 OCR。
"""
import logging
from datetime import datetime

from app.domain.ocr.models import OcrRun
from app.domain.task.models import InboundTask
from app.infra.db import SessionLocal

logger = logging.getLogger(__name__)


def recover_on_startup() -> None:
    db = SessionLocal()
    try:
        interrupted = db.query(OcrRun).filter_by(status="RUNNING").all()
        for run in interrupted:
            run.status = "FAILED"
            run.errorCode = "SERVICE_RESTARTED"
            run.errorMessage = "应用重启导致批次中断"
            run.finishedAt = datetime.now()

        pending = (db.query(InboundTask)
                   .filter(InboundTask.status.in_(["IMAGES_ACCEPTED", "PROCESSING"]))
                   .all())
        db.commit()

        from app.worker.queue import enqueue
        for task in pending:
            logger.info("恢复未完成的 OCR 任务: %s", task.id)
            enqueue("ocr", {"taskId": task.id})
    except Exception:
        db.rollback()
        logger.exception("启动恢复扫描失败")
    finally:
        db.close()
