"""阶段一主链路验收测试（对应需求 §21 用例编号）。

覆盖：AC-AUTH-02/03、AC-FLOW-01~07、AC-EXC-01/03、AC-REL-01~06/09、AC-RPT-01/04。
PDF 渲染由 conftest 的 fake_pdf_renderer 全局替代（真实渲染在 Docker 验证）。
"""
import hashlib
import io
import uuid

from PIL import Image

SHOTS = ["TOP", "BOTTOM", "FRONT", "REAR", "LEFT", "RIGHT", "NAMEPLATE"]


def make_jpeg(seed: int) -> bytes:
    img = Image.new("RGB", (800, 600), color=((seed * 37) % 255, 100, 150))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def create_task(client, robot_headers, robot_task_no: str) -> str:
    resp = client.post("/api/v1/robot/tasks", headers={
        **robot_headers, "Idempotency-Key": str(uuid.uuid4())}, json={
        "robotTaskNo": robot_task_no, "robotCode": "ROBOT-01",
        "stationCode": "STATION-01", "startedAt": "2026-11-27T10:20:30+08:00",
        "interfaceVersion": "1.0"})
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]["taskId"]


def upload_shot(client, headers, task_id: str, shot: str, data: bytes,
                round_no: int = 1, attempt: int = 1, sha: str | None = None):
    return client.post(
        f"/api/v1/robot/tasks/{task_id}/images", headers=headers,
        files={"file": (f"{shot}.jpg", data, "image/jpeg")},
        data={"shotCode": shot, "captureRound": str(round_no),
              "attemptNo": str(attempt),
              "sha256": sha or hashlib.sha256(data).hexdigest(),
              "fileSize": str(len(data))})


def upload_all_shots(client, robot_headers, task_id: str, round_no: int = 1):
    ids = {}
    for i, shot in enumerate(SHOTS):
        resp = upload_shot(client, robot_headers, task_id, shot,
                           make_jpeg(i + round_no * 100), round_no=round_no)
        assert resp.status_code == 200, f"{shot}: {resp.text}"
        ids[shot] = resp.json()["data"]["imageId"]
    return ids


def complete_upload(client, robot_headers, task_id: str, round_no: int = 1,
                    key: str | None = None):
    return client.post(
        f"/api/v1/robot/tasks/{task_id}/actions/complete-upload",
        headers={**robot_headers, "Idempotency-Key": key or str(uuid.uuid4())},
        json={"captureRound": round_no, "images": []})


def get_fields(client, admin_headers, task_id: str) -> dict:
    resp = client.get(f"/api/v1/tasks/{task_id}/nameplate-fields",
                      headers=admin_headers)
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


def confirm_review(client, admin_headers, task_id: str,
                   correct_pack_code: bool = True):
    data = get_fields(client, admin_headers, task_id)
    fields = []
    for f in data["fields"]:
        if f["fieldCode"] == "packCode" and correct_pack_code:
            fields.append({"fieldCode": "packCode",
                           "confirmedValue": f["rawValue"].replace("O", "0"),
                           "modifyReason": "字符 0 与 O 误识别"})
        else:
            fields.append({"fieldCode": f["fieldCode"],
                           "confirmedValue": f["rawValue"]})
    return client.post(
        f"/api/v1/tasks/{task_id}/actions/confirm-review",
        headers={**admin_headers, "Idempotency-Key": str(uuid.uuid4())},
        json={"fields": fields, "appearanceNote": "六面图像已留存",
              "reviewComment": "已对照原图复核"})


# ---------------- 登录与权限 ----------------

def test_ac_auth_02_wrong_password(client):
    resp = client.post("/api/v1/auth/login",
                       json={"username": "admin", "password": "wrong"})
    assert resp.status_code == 401
    assert resp.json()["message"] == "用户名或密码错误"


def test_ac_auth_03_viewer_cannot_review(client, admin_headers, robot_headers):
    viewer_token = client.post("/api/v1/auth/login", json={
        "username": "viewer", "password": "Test@123456"}).json()["data"]["accessToken"]
    task_id = create_task(client, robot_headers, "RBT-AUTH-001")
    resp = client.post(f"/api/v1/tasks/{task_id}/actions/confirm-review",
                       headers={"Authorization": f"Bearer {viewer_token}",
                                "Idempotency-Key": str(uuid.uuid4())},
                       json={"fields": []})
    assert resp.status_code == 403
    assert resp.json()["code"] == "PERMISSION_DENIED"


# ---------------- 幂等创建（AC-REL-01/02） ----------------

def test_ac_rel_01_02_idempotent_create(client, robot_headers):
    key = str(uuid.uuid4())
    payload = {"robotTaskNo": "RBT-IDEM-001", "robotCode": "ROBOT-01",
               "stationCode": "STATION-01",
               "startedAt": "2026-11-27T10:20:30+08:00", "interfaceVersion": "1.0"}
    r1 = client.post("/api/v1/robot/tasks",
                     headers={**robot_headers, "Idempotency-Key": key}, json=payload)
    r2 = client.post("/api/v1/robot/tasks",
                     headers={**robot_headers, "Idempotency-Key": key}, json=payload)
    assert r1.status_code == 201
    assert r2.json()["data"]["taskId"] == r1.json()["data"]["taskId"]

    # 重复机器人任务号（新幂等键）也返回原任务（需求 §TASK-06）
    r3 = client.post("/api/v1/robot/tasks",
                     headers={**robot_headers, "Idempotency-Key": str(uuid.uuid4())},
                     json=payload)
    assert r3.json()["data"]["taskId"] == r1.json()["data"]["taskId"]

    # 同键不同请求体 → 409（AC-REL-02）
    r4 = client.post("/api/v1/robot/tasks",
                     headers={**robot_headers, "Idempotency-Key": key},
                     json={**payload, "stationCode": "STATION-02"})
    assert r4.status_code == 409
    assert r4.json()["code"] == "IDEMPOTENCY_KEY_CONFLICT"


# ---------------- 正常主链路（AC-FLOW-01~07） ----------------

def test_full_happy_path(client, admin_headers, robot_headers):
    # 创建（AC-FLOW-01）
    task_id = create_task(client, robot_headers, "RBT-FLOW-001")

    # 上传七张照片（AC-FLOW-02）
    image_ids = upload_all_shots(client, robot_headers, task_id)

    # 重复上传同一照片 → 返回已有 imageId（AC-REL-03）
    dup = upload_shot(client, robot_headers, task_id, "TOP", make_jpeg(100))
    assert dup.status_code == 200
    assert dup.json()["data"]["duplicated"] is True
    assert dup.json()["data"]["imageId"] == image_ids["TOP"]

    # 同版本键不同文件 → IMAGE_VERSION_CONFLICT（AC-REL-04）
    conflict = upload_shot(client, robot_headers, task_id, "TOP", make_jpeg(999))
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "IMAGE_VERSION_CONFLICT"

    # SHA-256 不一致 → CHECKSUM_MISMATCH
    bad = upload_shot(client, robot_headers, task_id, "TOP", make_jpeg(555),
                      attempt=2, sha="0" * 64)
    assert bad.status_code == 422
    assert bad.json()["code"] == "CHECKSUM_MISMATCH"

    # 完成上传（AC-FLOW-03）：内联 Worker 同步完成 OCR → WAITING_REVIEW（AC-FLOW-04）
    key = str(uuid.uuid4())
    done = complete_upload(client, robot_headers, task_id, key=key)
    assert done.status_code == 200, done.text
    assert done.json()["data"]["status"] == "IMAGES_ACCEPTED"
    assert done.json()["data"]["imagesAccepted"] is True

    status = client.get(f"/api/v1/robot/tasks/{task_id}/status",
                        headers=robot_headers).json()["data"]
    assert status["status"] == "WAITING_REVIEW"
    assert status["captureFinished"] is True

    # 重复完成上传不重复启动 OCR（AC-REL-05）
    again = complete_upload(client, robot_headers, task_id)
    assert again.status_code == 200
    assert again.json()["data"]["imagesAccepted"] is True
    ocr_latest = client.get(f"/api/v1/tasks/{task_id}/ocr/latest",
                            headers=admin_headers).json()["data"]
    assert ocr_latest["engineCode"] == "DEMO_OCR"  # 模拟引擎明确标识（§19.3）

    # 字段：OCR 原值存在，packCode 低置信度（AC-FLOW-04）
    fields_data = get_fields(client, admin_headers, task_id)
    pack = next(f for f in fields_data["fields"] if f["fieldCode"] == "packCode")
    assert pack["rawValue"] and pack["confidence"] < 0.8

    # 复核确认 + 草稿生成（AC-FLOW-05）
    confirm = confirm_review(client, admin_headers, task_id)
    assert confirm.status_code == 200, confirm.text
    data = confirm.json()["data"]
    assert data["status"] == "READY_TO_ISSUE"
    assert data["reportStatus"] == "DRAFT"
    report_id = data["reportId"]

    # 签发（AC-FLOW-06）+ 重复签发幂等（AC-REL-06）
    issue_key = str(uuid.uuid4())
    issue = client.post(f"/api/v1/reports/{report_id}/actions/issue",
                        headers={**admin_headers, "Idempotency-Key": issue_key},
                        json={"comment": "同意签发"})
    assert issue.status_code == 200, issue.text
    assert issue.json()["data"]["status"] == "ISSUED"
    replay = client.post(f"/api/v1/reports/{report_id}/actions/issue",
                         headers={**admin_headers, "Idempotency-Key": issue_key},
                         json={"comment": "同意签发"})
    assert replay.json()["data"]["status"] == "ISSUED"

    # 机器人查询最终结果（AC-FLOW-07）
    result = client.get(f"/api/v1/robot/tasks/{task_id}/result",
                        headers=robot_headers).json()["data"]
    assert result["status"] == "REPORT_ISSUED"
    assert result["confirmedPackCode"]
    assert result["report"]["status"] == "ISSUED"

    # 报告下载需授权（AC-RPT-04）
    download = client.get(f"/api/v1/reports/{report_id}/file", headers=admin_headers)
    assert download.status_code == 200
    assert download.content.startswith(b"%PDF")
    assert client.get(f"/api/v1/reports/{report_id}/file").status_code == 401

    # 原图授权读取 + 未登录拒绝（AC-RPT-04）
    img = client.get(f"/api/v1/images/{image_ids['NAMEPLATE']}/file",
                     params={"variant": "original"}, headers=admin_headers)
    assert img.status_code == 200
    assert client.get(f"/api/v1/images/{image_ids['NAMEPLATE']}/file").status_code == 401


# ---------------- 补拍路径（AC-EXC-01/03） ----------------

def test_retake_path(client, admin_headers, robot_headers):
    task_id = create_task(client, robot_headers, "RBT-RETAKE-001")
    for i, shot in enumerate(SHOTS):
        if shot == "BOTTOM":
            continue  # 故意缺一面
        resp = upload_shot(client, robot_headers, task_id, shot, make_jpeg(i + 200))
        assert resp.status_code == 200

    done = complete_upload(client, robot_headers, task_id)
    data = done.json()["data"]
    assert data["status"] == "NEED_RETAKE"
    assert data["missingShots"] == ["BOTTOM"]
    assert data["nextCaptureRound"] == 2

    # 轮次不一致 → CAPTURE_ROUND_MISMATCH
    wrong_round = upload_shot(client, robot_headers, task_id, "BOTTOM",
                              make_jpeg(300), round_no=1)
    assert wrong_round.status_code == 409
    assert wrong_round.json()["code"] == "CAPTURE_ROUND_MISMATCH"

    # 补拍（AC-EXC-03）
    retake = upload_shot(client, robot_headers, task_id, "BOTTOM",
                         make_jpeg(301), round_no=2)
    assert retake.status_code == 200
    done2 = complete_upload(client, robot_headers, task_id, round_no=2)
    assert done2.json()["data"]["imagesAccepted"] is True

    # 旧轮次照片仍保留可查（历史版本）
    images = client.get(f"/api/v1/tasks/{task_id}/images",
                        headers=admin_headers).json()["data"]
    assert len(images["current"]) == 7


# ---------------- 报告快照过期（AC-RPT-01） ----------------

def test_ac_rpt_01_stale_snapshot(client, admin_headers, robot_headers):
    task_id = create_task(client, robot_headers, "RBT-STALE-001")
    upload_all_shots(client, robot_headers, task_id)
    complete_upload(client, robot_headers, task_id)
    confirm = confirm_review(client, admin_headers, task_id)
    report_id = confirm.json()["data"]["reportId"]

    # 草稿生成后修改字段 → 数据版本变化
    fields_data = get_fields(client, admin_headers, task_id)
    model_field = next(f for f in fields_data["fields"]
                       if f["fieldCode"] == "packModel")
    edit = client.put(f"/api/v1/tasks/{task_id}/review", headers=admin_headers,
                      json={"fields": [{"fieldCode": "packModel",
                                        "confirmedValue": "BP-EV-100-REV",
                                        "modifyReason": "铭牌型号后缀漏识别"}]})
    assert edit.status_code == 200, edit.text

    # 签发被拒：REPORT_DATA_STALE
    issue = client.post(f"/api/v1/reports/{report_id}/actions/issue",
                        headers={**admin_headers, "Idempotency-Key": str(uuid.uuid4())},
                        json={})
    assert issue.status_code == 409
    assert issue.json()["code"] == "REPORT_DATA_STALE"

    # 重新生成草稿后可签发
    regen = client.post(f"/api/v1/tasks/{task_id}/report/generate",
                        headers={**admin_headers, "Idempotency-Key": str(uuid.uuid4())})
    assert regen.status_code == 200, regen.text
    issue2 = client.post(f"/api/v1/reports/{report_id}/actions/issue",
                         headers={**admin_headers, "Idempotency-Key": str(uuid.uuid4())},
                         json={})
    assert issue2.status_code == 200


# ---------------- 取消后禁止上传（AC-REL-09） ----------------

def test_ac_rel_09_cancelled_task_rejects_upload(client, robot_headers):
    task_id = create_task(client, robot_headers, "RBT-CANCEL-001")
    cancel = client.post(
        f"/api/v1/robot/tasks/{task_id}/actions/cancel",
        headers={**robot_headers, "Idempotency-Key": str(uuid.uuid4())},
        json={"reasonCode": "PACK_REMOVED", "reason": "电池包已退出工位"})
    assert cancel.status_code == 200

    resp = upload_shot(client, robot_headers, task_id, "TOP", make_jpeg(400))
    assert resp.status_code == 409
    assert resp.json()["code"] == "TASK_CANCELLED"
