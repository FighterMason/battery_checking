"""验收用例补齐（对应需求 §21 用例编号）。

覆盖：AC-AUTH-01、AC-FLOW-08、AC-EXC-04/05/08、AC-REL-07/08、
AC-RPT-03/05/06。其余用例见 test_phase1_flow.py / test_phase2.py /
test_phase3_seed.py / test_packcode.py。
"""
import hashlib
import io
import sys
import types
import uuid

from PIL import Image

from tests.test_phase1_flow import (SHOTS, complete_upload, confirm_review,
                                    create_task, get_fields, make_jpeg,
                                    upload_all_shots, upload_shot)

# 在 conftest 的 fake_pdf_renderer 生效前（收集阶段）捕获真实渲染函数，
# 供 AC-RPT-06 注入假 weasyprint 后调用
from app.domain.report.renderer import render_pdf as _real_render_pdf


def make_jpeg_with_marker(marker: bytes) -> bytes:
    """JPEG 字节中嵌入演示钩子标记（COM 段，解码不受影响）。"""
    img = Image.new("RGB", (800, 600), color=(200, 120, 60))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    data = buf.getvalue()
    com = b"\xff\xfe" + (len(marker) + 2).to_bytes(2, "big") + marker
    return data[:2] + com + data[2:]


def upload_marker_nameplate(client, robot_headers, task_id: str, marker: bytes):
    """上传 6 面普通照片 + 带钩子的铭牌，并完成上传（内联执行 OCR）。"""
    for i, shot in enumerate(SHOTS[:-1]):
        resp = upload_shot(client, robot_headers, task_id, shot, make_jpeg(i + 7))
        assert resp.status_code == 200, resp.text
    resp = upload_shot(client, robot_headers, task_id, "NAMEPLATE",
                       make_jpeg_with_marker(marker))
    assert resp.status_code == 200, resp.text
    resp = complete_upload(client, robot_headers, task_id)
    assert resp.status_code == 200, resp.text


# ---------------- AC-AUTH-01 正确账号登录 ----------------

def test_ac_auth_01_login_and_me(client):
    resp = client.post("/api/v1/auth/login",
                       json={"username": "admin", "password": "Test@123456"})
    assert resp.status_code == 200
    token = resp.json()["data"]["accessToken"]
    me = client.get("/api/v1/auth/me",
                    headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    data = me.json()["data"]
    assert data["username"] == "admin"
    assert "ADMIN" in data["roleCodes"]


# ---------------- AC-FLOW-08 按编码追溯 ----------------

def test_ac_flow_08_trace_by_pack_code(client, admin_headers, robot_headers):
    """确认编码后可追溯：任务检索、字段确认值、修改记录、报告。"""
    task_id = create_task(client, robot_headers, "RBT-TRACE-001")
    upload_all_shots(client, robot_headers, task_id)
    resp = complete_upload(client, robot_headers, task_id)
    assert resp.json()["data"]["imagesAccepted"] is True

    resp = confirm_review(client, admin_headers, task_id)  # 含 packCode 人工校正
    assert resp.status_code == 200, resp.text
    report_id = resp.json()["data"]["reportId"]
    assert report_id

    fields = get_fields(client, admin_headers, task_id)
    pack = next(f for f in fields["fields"] if f["fieldCode"] == "packCode")
    assert pack["confirmedValue"]

    # 1) 按编码检索任务
    resp = client.get(f"/api/v1/tasks?packCode={pack['confirmedValue']}",
                      headers=admin_headers)
    assert resp.status_code == 200
    items = resp.json()["data"]["items"]
    assert any(t["taskId"] == task_id for t in items)

    # 2) 修改记录可查（field_change_log，需求 §10.8）
    resp = client.get(f"/api/v1/tasks/{task_id}/change-logs", headers=admin_headers)
    assert resp.status_code == 200
    logs = resp.json()["data"]["items"]
    pack_log = next(l for l in logs if l["fieldCode"] == "packCode")
    assert pack_log["oldValue"] != pack_log["newValue"]
    assert pack_log["modifyReason"]

    # 3) 照片与报告可追溯
    resp = client.get(f"/api/v1/tasks/{task_id}/images", headers=admin_headers)
    assert len(resp.json()["data"]["current"]) == 7
    resp = client.get(f"/api/v1/reports/{report_id}", headers=admin_headers)
    assert resp.status_code == 200
    assert resp.json()["data"]["status"] == "DRAFT"


# ---------------- AC-EXC-04 超过最大补拍轮次 ----------------

def test_ac_exc_04_retake_limit_to_manual(client, admin_headers, robot_headers):
    task_id = create_task(client, robot_headers, "RBT-RETLIMIT-001")
    # 第 1 轮只传 6 张（缺铭牌）→ NEED_RETAKE，轮次递增
    for i, shot in enumerate(SHOTS[:-1]):
        assert upload_shot(client, robot_headers, task_id, shot,
                           make_jpeg(i)).status_code == 200
    resp = complete_upload(client, robot_headers, task_id, round_no=1)
    data = resp.json()["data"]
    assert data["status"] == "NEED_RETAKE" and data["nextCaptureRound"] == 2

    # 第 2 轮仍缺失 → NEED_RETAKE
    resp = complete_upload(client, robot_headers, task_id, round_no=2)
    assert resp.json()["data"]["status"] == "NEED_RETAKE"

    # 第 3 轮仍缺失 → 达到上限，转人工，不无限补拍
    resp = complete_upload(client, robot_headers, task_id, round_no=3)
    data = resp.json()["data"]
    assert data["status"] == "MANUAL_PROCESSING"
    assert data["captureFinished"] is False

    # 状态日志触发器与异常登记
    detail = client.get(f"/api/v1/tasks/{task_id}",
                        headers=admin_headers).json()["data"]
    assert any(l["trigger"] == "complete-upload.retake-limit"
               for l in detail["statusLogs"])
    resp = client.get(f"/api/v1/exceptions?taskId={task_id}",
                      headers=admin_headers)
    codes = [e["exceptionCode"] for e in resp.json()["data"]["items"]]
    assert "RETAKE_LIMIT_EXCEEDED" in codes

    # 已达上限后再次完成上传被拒绝（状态机收口，不回到补拍）
    resp = complete_upload(client, robot_headers, task_id, round_no=3)
    assert resp.status_code == 409


# ---------------- AC-EXC-05 OCR 无结果 → 人工录入 ----------------

def test_ac_exc_05_ocr_empty_manual_entry(client, admin_headers, robot_headers):
    task_id = create_task(client, robot_headers, "RBT-OCREMPTY-001")
    upload_marker_nameplate(client, robot_headers, task_id, b"DEMO_OCR_EMPTY")

    # OCR 无结果：转人工处理 + 登记异常
    detail = client.get(f"/api/v1/tasks/{task_id}",
                        headers=admin_headers).json()["data"]
    assert detail["status"] == "MANUAL_PROCESSING"
    resp = client.get(f"/api/v1/exceptions?taskId={task_id}",
                      headers=admin_headers)
    codes = [e["exceptionCode"] for e in resp.json()["data"]["items"]]
    assert "OCR_NO_RESULT" in codes

    # 人工录入全部字段（OCR 无结果时不落字段行，走 MANUAL 补录通道；
    # 与原值不一致必须给修改原因）→ 可继续复核
    from app.domain.ocr.validation import FIELD_DEFS
    manual = {
        "packCode": "DEMPB01ABCDEF1G1A0000123",
        "manufacturer": "人工录入制造商",
        "packModel": "BP-EV-100",
        "nominalVoltage": "355.2V",
        "ratedCapacity": "150Ah",
        "ratedEnergy": "53.3kWh",
        "productionDate": "2026-10-15",
        "batteryChemistry": "磷酸铁锂",
    }
    payload = [{"fieldCode": fdef.code,
                "confirmedValue": manual.get(fdef.code),
                "modifyReason": "OCR 无结果，人工对照铭牌录入"}
               for fdef in FIELD_DEFS]
    resp = client.post(
        f"/api/v1/tasks/{task_id}/actions/confirm-review",
        headers={**admin_headers, "Idempotency-Key": str(uuid.uuid4())},
        json={"fields": payload, "reviewComment": "人工录入复核"})
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["status"] == "READY_TO_ISSUE"
    assert data["reportId"]

    # 录入值全部留痕
    logs = client.get(f"/api/v1/tasks/{task_id}/change-logs",
                      headers=admin_headers).json()["data"]["items"]
    assert {l["fieldCode"] for l in logs} >= set(manual)


# ---------------- AC-EXC-08 报告生成失败可重试 ----------------

def test_ac_exc_08_report_generation_failure_retry(client, admin_headers,
                                                   robot_headers):
    import app.domain.report.service as report_service_mod

    task_id = create_task(client, robot_headers, "RBT-RPTFAIL-001")
    upload_all_shots(client, robot_headers, task_id)
    complete_upload(client, robot_headers, task_id)

    # 模拟 PDF 引擎故障：确认复核成功但报告生成失败
    original = report_service_mod.renderer.render_pdf

    def boom(*a, **kw):
        raise RuntimeError("模拟 PDF 引擎故障")

    report_service_mod.renderer.render_pdf = boom
    try:
        resp = confirm_review(client, admin_headers, task_id)
    finally:
        report_service_mod.renderer.render_pdf = original

    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["status"] == "READY_TO_ISSUE"  # 复核结论不丢失
    assert data["reportId"] is None            # 但报告未生成

    # 失败留痕（异常中心可检索）
    resp = client.get(f"/api/v1/exceptions?taskId={task_id}",
                      headers=admin_headers)
    codes = [e["exceptionCode"] for e in resp.json()["data"]["items"]]
    assert "REPORT_GENERATION_FAILED" in codes

    # 无需重新拍照：引擎恢复后重试生成草稿
    resp = client.post(f"/api/v1/tasks/{task_id}/report/generate",
                       headers={**admin_headers,
                                "Idempotency-Key": str(uuid.uuid4())})
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"]["status"] == "DRAFT"
    detail = client.get(f"/api/v1/tasks/{task_id}",
                        headers=admin_headers).json()["data"]
    assert detail["report"]["reportNo"] == resp.json()["data"]["reportNo"]


# ---------------- AC-REL-07 上传中断后恢复 ----------------

def test_ac_rel_07_resume_after_interruption(client, admin_headers, robot_headers):
    task_id = create_task(client, robot_headers, "RBT-RESUME-001")
    # 前 4 张上传后“中断”（不再继续）
    first_ids = {}
    for i, shot in enumerate(SHOTS[:4]):
        resp = upload_shot(client, robot_headers, task_id, shot, make_jpeg(i))
        assert resp.status_code == 200
        first_ids[shot] = resp.json()["data"]["imageId"]

    # 恢复后继续传剩余 3 张：原任务与前 4 张仍有效（imageId 不变）
    for i, shot in enumerate(SHOTS[4:], start=4):
        resp = upload_shot(client, robot_headers, task_id, shot, make_jpeg(i))
        assert resp.status_code == 200

    resp = complete_upload(client, robot_headers, task_id)
    data = resp.json()["data"]
    assert data["imagesAccepted"] is True

    current = client.get(f"/api/v1/tasks/{task_id}/images",
                         headers=admin_headers).json()["data"]["current"]
    by_shot = {i["shotCode"]: i["imageId"] for i in current}
    for shot, image_id in first_ids.items():
        assert by_shot[shot] == image_id


# ---------------- AC-REL-08 后端重启恢复 ----------------

def test_ac_rel_08_recovery_scan(client, admin_headers, robot_headers):
    from app.domain.ocr.models import OcrRun
    from app.domain.task.models import InboundTask
    from app.infra.db import SessionLocal
    from app.worker.recovery import recover_on_startup

    # 正常走完 OCR 的任务，人为回拨到“重启瞬间”的中间态
    task_id = create_task(client, robot_headers, "RBT-RECOVER-001")
    upload_all_shots(client, robot_headers, task_id)
    complete_upload(client, robot_headers, task_id)

    db = SessionLocal()
    try:
        task = db.get(InboundTask, task_id)
        task.status = "PROCESSING"  # 模拟重启时正卡在 OCR 中
        run = (db.query(OcrRun).filter_by(taskId=task_id)
               .order_by(OcrRun.startedAt.desc()).first())
        run.status = "RUNNING"      # 模拟批次中断
        db.commit()
    finally:
        db.close()

    recover_on_startup()  # 内联模式下重入队会同步重新执行 OCR

    detail = client.get(f"/api/v1/tasks/{task_id}",
                        headers=admin_headers).json()["data"]
    assert detail["status"] == "WAITING_REVIEW"  # 恢复扫描重跑成功

    db = SessionLocal()
    try:
        runs = (db.query(OcrRun).filter_by(taskId=task_id)
                .order_by(OcrRun.startedAt).all())
        interrupted = [r for r in runs if r.errorCode == "SERVICE_RESTARTED"]
        assert interrupted and interrupted[0].status == "FAILED"
        assert any(r.status == "SUCCEEDED" for r in runs)
    finally:
        db.close()


# ---------------- AC-RPT-03 下载报告记录审计 ----------------

def test_ac_rpt_03_download_audited(client, admin_headers, robot_headers):
    task_id = create_task(client, robot_headers, "RBT-DOWNLOAD-001")
    upload_all_shots(client, robot_headers, task_id)
    complete_upload(client, robot_headers, task_id)
    report_id = confirm_review(client, admin_headers,
                               task_id).json()["data"]["reportId"]

    resp = client.get(f"/api/v1/reports/{report_id}/file", headers=admin_headers)
    assert resp.status_code == 200
    assert resp.content.startswith(b"%PDF")

    logs = client.get("/api/v1/audit-logs?action=report.downloaded",
                      headers=admin_headers).json()["data"]["items"]
    assert any(l["objectId"] == report_id for l in logs)


# ---------------- AC-RPT-05 伪装扩展名文件 ----------------

def test_ac_rpt_05_fake_extension_rejected(client, robot_headers):
    task_id = create_task(client, robot_headers, "RBT-FAKEEXT-001")
    fake = b"this is not a jpeg at all, just text pretending"
    resp = upload_shot(client, robot_headers, task_id, "TOP", fake)
    assert resp.status_code == 422
    assert resp.json()["code"] == "IMAGE_FILE_CORRUPTED"

    # 不进入有效照片
    status = client.get(f"/api/v1/robot/tasks/{task_id}/status",
                        headers=robot_headers).json()["data"]
    assert status["imagesAccepted"] is False


# ---------------- AC-RPT-06 PDF 未采集字段如实标示 ----------------

def test_ac_rpt_06_missing_field_marked_not_fabricated():
    """注入假 weasyprint 捕获 HTML：未采集字段显示“未采集”，无编造值。"""
    captured: dict = {}

    class FakeHTML:
        def __init__(self, string: str):
            captured["html"] = string

        def write_pdf(self) -> bytes:
            return b"%PDF-1.4 captured"

    fake_module = types.ModuleType("weasyprint")
    fake_module.HTML = FakeHTML
    sys.modules["weasyprint"] = fake_module
    try:
        snapshot = {
            "templateVersion": "TPL-1.1", "dataVersion": 1,
            "task": {"taskId": "TSK-X", "robotTaskNo": "RBT-X",
                     "robotCode": "ROBOT-01", "stationCode": "STATION-01",
                     "createdAt": "2026-11-28T10:00:00+08:00",
                     "reviewedAt": None},
            "review": {"appearanceNote": None, "reviewComment": None},
            "fields": [
                {"fieldCode": "packCode", "fieldName": "电池包编码",
                 "confirmedValue": "DEMPB01ABCDEF1G1A0000123", "corrected": False},
                {"fieldCode": "ratedEnergy", "fieldName": "额定能量",
                 "confirmedValue": None, "corrected": False},
            ],
            "images": [],
        }
        pdf = _real_render_pdf(snapshot, report_no="RPT-TEST-001", version=1,
                               status="DRAFT", load_image=lambda k: b"",
                               generated_at=__import__("datetime")
                               .datetime.now())
        assert pdf.startswith(b"%PDF")
    finally:
        del sys.modules["weasyprint"]

    html = captured["html"]
    assert "未采集" in html                      # 空值如实标示
    assert "RPT-TEST-001" in html
    # 国标编码解析条渲染（编码可解析时）
    assert "code-anatomy" in html and "厂商代码" in html
    assert "DEMPB01ABCDEF1G1A0000123" in html
    # 未采集字段不得出现编造值
    energy_row = html.split("额定能量")[1].split("</tr>")[0]
    assert "未采集" in energy_row


def test_ac_rpt_06_unparseable_code_omits_anatomy():
    """编码结构不符时不渲染解析条（不编造解析结果）。"""
    from app.domain.report.renderer import _code_anatomy
    assert _code_anatomy("SHORT-CODE") == ""
    assert _code_anatomy(None) == ""
