"""演示数据种子测试（需求 §20.3）：7 场景齐备、状态正确、幂等。

对应 scripts/seed_demo_data.py；渲染由 conftest fake_pdf_renderer 替代。
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from app.domain.exception.models import TaskException  # noqa: E402
from app.domain.report.models import Report  # noqa: E402
from app.domain.task.models import InboundTask  # noqa: E402
from app.infra.db import SessionLocal  # noqa: E402
from seed_demo_data import seed  # noqa: E402

EXPECTED_STATUS = {
    "DEMO-01": "REPORT_ISSUED",
    "DEMO-02": "WAITING_REVIEW",
    "DEMO-03": "NEED_RETAKE",
    "DEMO-04": "MANUAL_PROCESSING",
    "DEMO-05": "WAITING_REVIEW",
    "DEMO-06": "FAILED",
    "DEMO-07": "CANCELLED",
}


@pytest.fixture(scope="module")
def seeded(client):
    db = SessionLocal()
    try:
        created = seed(db)
        db.commit()
        return created
    finally:
        db.close()


def test_seed_creates_seven_scenarios(client, seeded):
    assert len(seeded) == 7
    db = SessionLocal()
    try:
        tasks = {t.robotTaskNo: t for t in db.query(InboundTask)
                 .filter(InboundTask.dataSource == "DEMO").all()}
        assert set(tasks) == set(EXPECTED_STATUS)
        for no, status in EXPECTED_STATUS.items():
            assert tasks[no].status == status, f"{no} 应为 {status}，实际 {tasks[no].status}"
        assert tasks["DEMO-06"].failedStage == "OCR"
    finally:
        db.close()


def test_seed_issued_report_and_exceptions(client, seeded):
    db = SessionLocal()
    try:
        demo01 = db.query(InboundTask).filter_by(robotTaskNo="DEMO-01").one()
        report = (db.query(Report).filter_by(taskId=demo01.id)
                  .order_by(Report.version.desc()).first())
        assert report is not None and report.status == "ISSUED"

        demo06 = db.query(InboundTask).filter_by(robotTaskNo="DEMO-06").one()
        exc = (db.query(TaskException)
               .filter_by(taskId=demo06.id, exceptionCode="OCR_SERVICE_UNAVAILABLE")
               .first())
        assert exc is not None and exc.status == "OPEN"

        demo04 = db.query(InboundTask).filter_by(robotTaskNo="DEMO-04").one()
        assert (db.query(TaskException)
                .filter_by(taskId=demo04.id, exceptionCode="OCR_NO_RESULT")
                .first()) is not None
    finally:
        db.close()


def test_seed_idempotent(client, seeded):
    db = SessionLocal()
    try:
        assert seed(db) == []  # 二次执行全部跳过
        db.commit()
    finally:
        db.close()
