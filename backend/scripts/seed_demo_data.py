"""演示数据种子（需求 §20.3）：7 个场景任务，dataSource=DEMO，便于清理。

用法：
    python scripts/seed_demo_data.py

全程走真实服务层（创建→上传→完成上传→OCR→复核→签发），
OCR 强制内联执行；合成照片为 PIL 生成的 JPEG，特殊场景经 JPEG COM
段嵌入 DEMO_OCR_EMPTY / DEMO_OCR_ERROR 钩子（见 mock 适配器）。
幂等：已存在的场景任务自动跳过。
"""
import hashlib
import io
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image, ImageDraw

from app.bootstrap import init_base_data
from app.core.config import get_settings
from app.domain.image import service as image_service
from app.domain.ocr.models import NameplateField
from app.domain.report import service as report_service
from app.domain.report.models import Report
from app.domain.review import service as review_service
from app.domain.task import service as task_service
from app.domain.task.models import InboundTask
from app.domain.user.models import SysUser
from app.infra.db import SessionLocal, register_models, Base, engine
from app.infra.storage.base import get_storage

SHOTS = ["TOP", "BOTTOM", "FRONT", "REAR", "LEFT", "RIGHT", "NAMEPLATE"]
_SHOT_COLOR = {
    "TOP": (70, 130, 180), "BOTTOM": (100, 100, 100), "FRONT": (60, 160, 90),
    "REAR": (170, 90, 60), "LEFT": (150, 110, 170), "RIGHT": (190, 150, 60),
    "NAMEPLATE": (240, 240, 235),
}


def make_jpeg(shot: str, label: str, marker: bytes | None = None) -> bytes:
    """生成带方位标注的合成照片；marker 经 JPEG COM 段嵌入（解码器忽略）。"""
    img = Image.new("RGB", (800, 600), _SHOT_COLOR[shot])
    draw = ImageDraw.Draw(img)
    draw.text((40, 40), f"{label} / {shot}", fill=(255, 255, 255))
    if shot == "NAMEPLATE":
        draw.rectangle([80, 150, 720, 450], outline=(30, 30, 30), width=4)
        draw.text((110, 180), "BATTERY PACK NAMEPLATE (DEMO)", fill=(30, 30, 30))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=88)
    data = buf.getvalue()
    if marker:
        com = b"\xff\xfe" + struct.pack(">H", len(marker) + 2) + marker
        data = data[:2] + com + data[2:]  # SOI 之后插入 COM 段
    return data


def upload_shot(db, task, robot_code: str, shot: str, label: str,
                marker: bytes | None = None):
    data = make_jpeg(shot, label, marker)
    image_service.receive_image(
        db, get_storage(), task,
        actor_type="ROBOT", actor_id=robot_code, robot_code=robot_code,
        shot_code=shot, capture_round=task.captureRound, attempt_no=1,
        captured_at=None, camera_code="CAM-DEMO",
        sha256_expected=hashlib.sha256(data).hexdigest(),
        file_size_expected=len(data),
        filename=f"{shot.lower()}-demo.jpg", data=data,
    )


def upload_all(db, task, robot_code: str, label: str,
               nameplate_marker: bytes | None = None):
    for shot in SHOTS:
        upload_shot(db, task, robot_code, shot, label,
                    nameplate_marker if shot == "NAMEPLATE" else None)


def complete(db, task, robot_code: str):
    return image_service.complete_upload(
        db, task, capture_round=task.captureRound,
        actor_type="ROBOT", actor_id=robot_code, robot_code=robot_code)


def ocr_fields_input(db, task) -> list[dict]:
    """以 OCR 原值作为确认值（与原值一致无需 modifyReason）。"""
    fields = db.query(NameplateField).filter_by(taskId=task.id).all()
    return [{"fieldCode": f.fieldCode, "confirmedValue": f.rawValue,
             "modifyReason": None} for f in fields if f.rawValue]


def confirm_all(db, task, actor_id: str) -> dict:
    return review_service.confirm_review(
        db, task, fields_input=ocr_fields_input(db, task),
        appearance_note="外观完好，无磕碰划伤", review_comment="演示数据：复核通过",
        actor_id=actor_id)


def seed(db) -> list[str]:
    settings = get_settings()
    settings.worker_inline = True  # 脚本内同步执行 OCR，不依赖 Worker 线程

    init = init_base_data(db)  # 幂等：用户/机器人不存在才创建
    robot_code = init["robotCode"]
    from app.domain.robot_device.models import RobotDevice
    robot = db.query(RobotDevice).filter_by(robotCode=robot_code).one()
    station_code = robot.stationCode
    users = {u.username: u for u in db.query(SysUser).all()}
    operator_id = users["operator"].id
    reviewer_id = users["reviewer"].id

    done: list[str] = []

    def already(no: str) -> InboundTask | None:
        return (db.query(InboundTask)
                .filter_by(robotCode=robot_code, robotTaskNo=no).first())

    def new_task(no: str) -> InboundTask:
        task, _ = task_service.create_robot_task(
            db, robot_task_no=no, robot_code=robot_code,
            station_code=station_code, required_shots=None,
            actor_id=robot_code)
        task.dataSource = "DEMO"
        return task

    # 1. 完整正常任务，已签发
    if not already("DEMO-01"):
        t = new_task("DEMO-01")
        upload_all(db, t, robot_code, "DEMO-01")
        complete(db, t, robot_code)
        result = confirm_all(db, t, operator_id)
        report = db.get(Report, result["reportId"]) if result["reportId"] else None
        if report:
            report_service.issue(db, report, actor_id=reviewer_id,
                                 comment="演示数据：复核资料完整，同意签发")
        done.append("DEMO-01 已签发")

    # 2. 待人工复核（packCode 低置信度 0.72，天然满足）
    if not already("DEMO-02"):
        t = new_task("DEMO-02")
        upload_all(db, t, robot_code, "DEMO-02")
        complete(db, t, robot_code)
        done.append("DEMO-02 待复核")

    # 3. 铭牌模糊 → 人工退回补拍
    if not already("DEMO-03"):
        t = new_task("DEMO-03")
        upload_all(db, t, robot_code, "DEMO-03")
        complete(db, t, robot_code)
        task_service.request_retake(db, t, shot_codes=["NAMEPLATE"],
                                    reasons=["模糊"], comment="铭牌文字不清晰，请重拍",
                                    actor_id=operator_id)
        done.append("DEMO-03 待补拍")

    # 4. OCR 无结果 → 待人工录入
    if not already("DEMO-04"):
        t = new_task("DEMO-04")
        upload_all(db, t, robot_code, "DEMO-04", nameplate_marker=b"DEMO_OCR_EMPTY")
        complete(db, t, robot_code)
        done.append("DEMO-04 人工录入")

    # 5. 电池包编码重复 → 复核页预警（确认值与 DEMO-01 相同）
    if not already("DEMO-05"):
        t = new_task("DEMO-05")
        upload_all(db, t, robot_code, "DEMO-05")
        complete(db, t, robot_code)
        first = already("DEMO-01")
        if first and first.confirmedPackCode:
            review_service.save_review(
                db, t,
                fields_input=[{"fieldCode": "packCode",
                               "confirmedValue": first.confirmedPackCode,
                               "modifyReason": "演示数据：模拟重复编码"}],
                appearance_note=None, review_comment=None, actor_id=operator_id)
        done.append("DEMO-05 编码重复")

    # 6. OCR 服务失败 → 重试入口（内联重试 ocr_max_retry 次后 FAILED）
    if not already("DEMO-06"):
        t = new_task("DEMO-06")
        upload_all(db, t, robot_code, "DEMO-06", nameplate_marker=b"DEMO_OCR_ERROR")
        complete(db, t, robot_code)
        done.append("DEMO-06 OCR失败可重试")

    # 7. 已取消任务
    if not already("DEMO-07"):
        t = new_task("DEMO-07")
        task_service.cancel_task(db, t, reason="演示数据：客户取消入库",
                                 actor_type="USER", actor_id=operator_id)
        done.append("DEMO-07 已取消")

    return done


def main() -> None:
    register_models()
    Base.metadata.create_all(engine)
    db = SessionLocal()
    try:
        done = seed(db)
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
    print("演示数据就绪（dataSource=DEMO）：")
    for line in done:
        print(f"  [OK] {line}")
    if not done:
        print("  全部场景已存在，跳过")


if __name__ == "__main__":
    main()
