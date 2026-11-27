"""国标编码解析测试（GB/T 34014-2017，24 位基本结构）+ Mock 编码格式 + 复核接口解析结果。

用例基准：标准附录 A.1 示例 101PE052011A117AA0000100
= 厂商101 / 电池包P / 三元E / 规格05 / 追溯2011A11 / 2017-10-10(7AA) / 序列0000100
"""
from app.domain.ocr.packcode import parse_pack_code, validate_pack_code

STD_EXAMPLE = "101PE052011A117AA0000100"


def test_parse_standard_example():
    p = parse_pack_code(STD_EXAMPLE)
    assert p is not None
    assert p["manufacturerCode"] == "101"
    assert p["productType"] == "P" and p["productTypeName"] == "动力蓄电池包"
    assert p["batteryTypeCode"] == "E" and p["batteryTypeName"] == "三元材料电池"
    assert p["specCode"] == "05"
    assert p["traceCode"] == "2011A11"
    assert p["productionDate"] == "2017-10-10"  # 7=2017, A=10月, A=10日
    assert p["serialNo"] == "0000100"


def test_parse_lowercase_normalized():
    p = parse_pack_code(STD_EXAMPLE.lower())
    assert p is not None and p["manufacturerCode"] == "101"


def test_parse_rejects_bad_structure():
    assert parse_pack_code("PACK-123") is None                    # 长度不符
    assert parse_pack_code("101PE052011A117AA000010*") is None    # 非法字符
    assert parse_pack_code(None) is None
    assert parse_pack_code("") is None


def test_parse_year_cycle_picks_nearest():
    # 年份码 30 年循环：G 可以是 2026 或 2056，取距当前最近；G1A = 2026-01-10
    p = parse_pack_code("101PE052011A11G1A0000100")
    assert p is not None
    assert p["productionDate"] == "2026-01-10"


def test_parse_bad_date_segments():
    # 月份 Z 不在十六进制表内
    p = parse_pack_code("101PE052011A117Z10000100")
    assert p is not None and p["productionDate"] is None


def test_validate_pack_code_levels():
    assert validate_pack_code(STD_EXAMPLE) == ("VALID", None)
    status, msg = validate_pack_code("PACK-123")
    assert status == "WARNING" and "GB/T 34014" in msg
    # 产品类型 M=模块 → 预警非电池包
    status, msg = validate_pack_code("101ME052011A117AA0000100")
    assert status == "WARNING" and "蓄电池模块" in msg
    # 电池类型 X 未登记
    status, msg = validate_pack_code("101PX052011A117AA0000100")
    assert status == "WARNING" and "电池类型" in msg
    # 序列号段含字母
    status, msg = validate_pack_code("101PE052011A117AA00001A0")
    assert status == "WARNING" and "序列号" in msg
    # 日期段无法解析
    status, msg = validate_pack_code("101PE052011A117Z10000100")
    assert status == "WARNING" and "生产日期" in msg


def test_mock_ocr_generates_gb24_code(client, admin_headers, robot_headers):
    """走完整链路：Mock OCR 产出合法 24 位编码且复核接口返回解析结果。"""
    import uuid

    from tests.test_acceptance_extra import make_jpeg_with_marker
    from tests.test_phase1_flow import (complete_upload, create_task, make_jpeg,
                                        upload_shot, SHOTS)
    task_id = create_task(client, robot_headers, f"PKC-{uuid.uuid4().hex[:8]}")
    # 铭牌嵌入唯一标记：编码由图像哈希派生，避免与其他用例的确认编码重复
    # 触发 DUPLICATE_PACK_CODE 预警（那是另一条独立链路）
    for i, shot in enumerate(SHOTS):
        data = (make_jpeg_with_marker(uuid.uuid4().hex.encode())
                if shot == "NAMEPLATE" else make_jpeg(i + 900))
        assert upload_shot(client, robot_headers, task_id, shot,
                           data).status_code == 200
    complete_upload(client, robot_headers, task_id)

    resp = client.get(f"/api/v1/tasks/{task_id}/nameplate-fields", headers=admin_headers)
    data = resp.json()["data"]
    pack = next(f for f in data["fields"] if f["fieldCode"] == "packCode")
    assert len(pack["rawValue"]) == 24
    assert pack["validationStatus"] == "VALID"
    parsed = data["packCodeParsed"]
    assert parsed is not None
    assert parsed["productTypeName"] == "动力蓄电池包"
    assert parsed["manufacturerCode"] == "DEM"
    assert parsed["batteryTypeName"] == "磷酸铁锂电池"
    assert parsed["productionDate"] is not None
    assert parsed["productionDate"].startswith("2026")
    assert parsed["serialNo"].isdigit() and len(parsed["serialNo"]) == 7
