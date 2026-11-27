"""阶段二验收测试：补拍退回、异常中心、报告退回/作废/修订、审计、权限。

对应需求 §21：AC-AUTH-04、AC-EXC-02/06/07、AC-RPT-02 及 P1 流程。
"""
import uuid

from tests.test_phase1_flow import (SHOTS, complete_upload, confirm_review,
                                    create_task, get_fields, make_jpeg,
                                    upload_all_shots, upload_shot)


def _to_waiting_review(client, robot_headers, admin_headers, task_no: str) -> str:
    task_id = create_task(client, robot_headers, task_no)
    upload_all_shots(client, robot_headers, task_id)
    resp = complete_upload(client, robot_headers, task_id)
    assert resp.json()["data"]["imagesAccepted"] is True
    return task_id


# ---------------- 人工退回补拍（AC-EXC-02 延伸） ----------------

def test_manual_retake_flow(client, admin_headers, robot_headers):
    task_id = _to_waiting_review(client, robot_headers, admin_headers, "RBT-P2-RETAKE")

    resp = client.post(f"/api/v1/tasks/{task_id}/actions/retake",
                       headers=admin_headers,
                       json={"shotCodes": ["NAMEPLATE"], "reasons": ["IMAGE_BLUR"],
                             "comment": "铭牌反光，无法确认识别结果"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"]["status"] == "NEED_RETAKE"
    assert resp.json()["data"]["nextCaptureRound"] == 2

    # 被退回方位照片标记 REJECTED，其余仍有效
    images = client.get(f"/api/v1/tasks/{task_id}/images",
                        headers=admin_headers).json()["data"]
    nameplate = next(i for i in images["current"] if i["shotCode"] == "NAMEPLATE")
    assert nameplate["receiveStatus"] == "REJECTED"
    assert "IMAGE_BLUR" in nameplate["rejectReasons"]

    # 补拍新轮次 → 重新验收 → OCR → 待复核
    retake = upload_shot(client, robot_headers, task_id, "NAMEPLATE",
                         make_jpeg(777), round_no=2)
    assert retake.status_code == 200
    done = complete_upload(client, robot_headers, task_id, round_no=2)
    assert done.json()["data"]["imagesAccepted"] is True
    status = client.get(f"/api/v1/robot/tasks/{task_id}/status",
                        headers=robot_headers).json()["data"]
    assert status["status"] == "WAITING_REVIEW"


# ---------------- 必填字段校验（AC-EXC-06） ----------------

def test_confirm_requires_mandatory_fields(client, admin_headers, robot_headers):
    task_id = _to_waiting_review(client, robot_headers, admin_headers, "RBT-P2-REQ")
    resp = client.post(
        f"/api/v1/tasks/{task_id}/actions/confirm-review",
        headers={**admin_headers, "Idempotency-Key": str(uuid.uuid4())},
        json={"fields": []})
    assert resp.status_code == 422
    assert resp.json()["code"] == "REQUIRED_FIELD_MISSING"
    assert "packCode" in resp.json()["details"]["fields"]


# ---------------- 编码重复预警（AC-EXC-07） ----------------

def test_duplicate_pack_code_warning(client, admin_headers, robot_headers):
    task_a = _to_waiting_review(client, robot_headers, admin_headers, "RBT-P2-DUP-A")
    data_a = get_fields(client, admin_headers, task_a)
    pack_a = next(f for f in data_a["fields"] if f["fieldCode"] == "packCode")
    confirm_review(client, admin_headers, task_a)
    code_a = pack_a["rawValue"]

    task_b = _to_waiting_review(client, robot_headers, admin_headers, "RBT-P2-DUP-B")
    # 人工把 B 的编码改为与 A 相同（预警不禁止）
    resp = client.put(f"/api/v1/tasks/{task_b}/review", headers=admin_headers,
                      json={"fields": [{"fieldCode": "packCode",
                                        "confirmedValue": code_a,
                                        "modifyReason": "与历史任务编码一致"}]})
    assert resp.status_code == 200
    fields_b = get_fields(client, admin_headers, task_b)
    dup = fields_b["duplicatePackCode"]
    assert dup and dup["value"] == code_a
    assert any(t["taskId"] == task_a for t in dup["historyTasks"])


# ---------------- 报告退回 → 重新复核 → 签发 ----------------

def test_report_reject_and_reissue(client, admin_headers, robot_headers):
    task_id = _to_waiting_review(client, robot_headers, admin_headers, "RBT-P2-REJ")
    confirm = confirm_review(client, admin_headers, task_id)
    report_id = confirm.json()["data"]["reportId"]

    reject = client.post(f"/api/v1/reports/{report_id}/actions/reject",
                         headers=admin_headers,
                         json={"targetStatus": "WAITING_REVIEW",
                               "reason": "复核意见不完整"})
    assert reject.status_code == 200, reject.text

    task = client.get(f"/api/v1/tasks/{task_id}", headers=admin_headers).json()["data"]
    assert task["status"] == "WAITING_REVIEW"

    confirm2 = confirm_review(client, admin_headers, task_id)
    assert confirm2.status_code == 200, confirm2.text
    issue = client.post(f"/api/v1/reports/{report_id}/actions/issue",
                        headers={**admin_headers, "Idempotency-Key": str(uuid.uuid4())},
                        json={})
    assert issue.status_code == 200


# ---------------- 修订与作废（P1，AC-RPT-02 延伸） ----------------

def test_report_revise_and_void(client, admin_headers, robot_headers):
    task_id = _to_waiting_review(client, robot_headers, admin_headers, "RBT-P2-REV")
    confirm = confirm_review(client, admin_headers, task_id)
    report_id = confirm.json()["data"]["reportId"]
    issue = client.post(f"/api/v1/reports/{report_id}/actions/issue",
                        headers={**admin_headers, "Idempotency-Key": str(uuid.uuid4())},
                        json={})
    assert issue.status_code == 200

    # 已签发不可直接编辑：再次走草稿生成被拒（AC-RPT-02）
    regen = client.post(f"/api/v1/tasks/{task_id}/report/generate",
                        headers={**admin_headers, "Idempotency-Key": str(uuid.uuid4())})
    assert regen.status_code == 409

    # 修订产生 v2 草稿并可签发
    revise = client.post(f"/api/v1/reports/{report_id}/actions/revise",
                         headers={**admin_headers, "Idempotency-Key": str(uuid.uuid4())},
                         json={"reason": "字段勘误"})
    assert revise.status_code == 201, revise.text
    v2 = revise.json()["data"]
    assert v2["version"] == 2 and v2["status"] == "DRAFT"

    issue_v2 = client.post(f"/api/v1/reports/{v2['reportId']}/actions/issue",
                           headers={**admin_headers, "Idempotency-Key": str(uuid.uuid4())},
                           json={})
    assert issue_v2.status_code == 200, issue_v2.text

    # 作废 v1：保留文件与原因
    void = client.post(f"/api/v1/reports/{report_id}/actions/void",
                       headers={**admin_headers, "Idempotency-Key": str(uuid.uuid4())},
                       json={"reason": "已被 v2 修订替代"})
    assert void.status_code == 200
    detail = client.get(f"/api/v1/reports/{report_id}",
                        headers=admin_headers).json()["data"]
    assert detail["status"] == "VOID"


# ---------------- 异常中心 ----------------

def test_exception_center(client, admin_headers, robot_headers):
    # 制造缺图异常
    task_id = create_task(client, robot_headers, "RBT-P2-EXC")
    for i, shot in enumerate(SHOTS):
        if shot != "BOTTOM":
            upload_shot(client, robot_headers, task_id, shot, make_jpeg(i + 500))
    complete_upload(client, robot_headers, task_id)

    listing = client.get("/api/v1/exceptions", headers=admin_headers,
                         params={"taskId": task_id}).json()["data"]
    assert listing["total"] >= 1
    exc = listing["items"][0]
    assert exc["status"] == "OPEN"

    claim = client.post(f"/api/v1/exceptions/{exc['exceptionId']}/actions/claim",
                        headers=admin_headers)
    assert claim.json()["data"]["status"] == "PROCESSING"

    close = client.post(f"/api/v1/exceptions/{exc['exceptionId']}/actions/close",
                        headers=admin_headers,
                        json={"resolution": "已通知现场补拍"})
    assert close.json()["data"]["status"] == "CLOSED"


# ---------------- 审计日志与权限 ----------------

def test_audit_logs_admin_only(client, admin_headers):
    resp = client.get("/api/v1/audit-logs", headers=admin_headers,
                      params={"action": "auth.login"})
    assert resp.status_code == 200
    assert resp.json()["data"]["total"] > 0
    assert all(i["action"] == "auth.login" for i in resp.json()["data"]["items"])

    viewer_token = client.post("/api/v1/auth/login", json={
        "username": "viewer", "password": "Test@123456"}).json()["data"]["accessToken"]
    denied = client.get("/api/v1/audit-logs",
                        headers={"Authorization": f"Bearer {viewer_token}"})
    assert denied.status_code == 403


# ---------------- 修改密码（P1） ----------------

def test_change_password(client, admin_headers):
    resp = client.post("/api/v1/auth/change-password", headers=admin_headers,
                       json={"oldPassword": "Test@123456",
                             "newPassword": "NewPass@123"})
    assert resp.status_code == 200
    login = client.post("/api/v1/auth/login",
                        json={"username": "admin", "password": "NewPass@123"})
    assert login.status_code == 200
    # 改回，避免影响其他用例
    token = login.json()["data"]["accessToken"]
    client.post("/api/v1/auth/change-password",
                headers={"Authorization": f"Bearer {token}"},
                json={"oldPassword": "NewPass@123", "newPassword": "Test@123456"})


# ---------------- 停用机器人（AC-AUTH-04） ----------------

def test_ac_auth_04_disabled_robot(client, robot_headers):
    from app.domain.robot_device.models import RobotDevice
    from app.infra.db import SessionLocal

    db = SessionLocal()
    robot = db.query(RobotDevice).filter_by(robotCode="ROBOT-01").first()
    robot.status = "DISABLED"
    db.commit()
    db.close()
    try:
        resp = client.get("/api/v1/robot/config", headers=robot_headers,
                          params={"robotCode": "ROBOT-01"})
        assert resp.status_code == 403
        assert resp.json()["code"] == "ROBOT_DISABLED"
    finally:
        db = SessionLocal()
        robot = db.query(RobotDevice).filter_by(robotCode="ROBOT-01").first()
        robot.status = "ENABLED"
        db.commit()
        db.close()
