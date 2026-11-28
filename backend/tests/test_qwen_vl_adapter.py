"""Qwen-VL-OCR 适配器单元测试（不真实调用阿里云，httpx 全部 mock）。

覆盖：成功抽取（含代码围栏容错）、分段 content、不可解析输出留痕、
HTTP 错误/网络错误抛 OcrError（可重试）、未配置密钥快速失败。
"""
import io
import json

import pytest

from app.core.config import get_settings
from app.domain.ocr.adapters import qwen_vl
from app.domain.ocr.adapters.base import OcrError

FIELD_CODES = ["packCode", "manufacturer", "packModel", "nominalVoltage",
               "ratedCapacity", "ratedEnergy", "productionDate", "batteryChemistry"]


def _jpeg_bytes() -> bytes:
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (120, 90), (30, 60, 90)).save(buf, format="JPEG")
    return buf.getvalue()


class _FakeResp:
    def __init__(self, status_code=200, body=None, text=""):
        self.status_code = status_code
        self._body = body or {}
        self.text = text

    def json(self):
        return self._body


def _ok_body(content) -> dict:
    return {"model": "qwen-vl-ocr-2025-11-20",
            "choices": [{"message": {"content": content}}]}


@pytest.fixture
def qwen_settings(monkeypatch):
    monkeypatch.setenv("QWEN_API_KEY", "sk-test")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _patch_post(monkeypatch, resp=None, exc=None):
    def fake_post(url, json=None, timeout=None, headers=None):  # noqa: A002
        assert headers["Authorization"] == "Bearer sk-test"
        assert url.endswith("/chat/completions")
        if exc is not None:
            raise exc
        return resp
    monkeypatch.setattr(qwen_vl.httpx, "post", fake_post)


def test_success_with_fence(qwen_settings, monkeypatch):
    content = "```json\n" + json.dumps({
        "rawText": "XX电池\n型号 BP-100",
        "fields": {"packCode": "DEMPB01ABCDEFGJ1A1234567",
                   "manufacturer": "示例电池制造商有限公司",
                   "packModel": "BP-100", "nominalVoltage": "355.2V",
                   "ratedCapacity": None, "ratedEnergy": None,
                   "productionDate": "2026-10-15", "batteryChemistry": "磷酸铁锂"},
    }, ensure_ascii=False) + "\n```"
    _patch_post(monkeypatch, resp=_FakeResp(body=_ok_body(content)))

    result = qwen_vl.QwenVlOcrAdapter().recognize(_jpeg_bytes(), FIELD_CODES)

    assert result.status == "SUCCEEDED"
    assert result.engineCode == "QWEN_VL"
    assert result.engineVersion == "qwen-vl-ocr-2025-11-20"
    assert result.rawText == "XX电池\n型号 BP-100"
    by_code = {f.fieldCode: f.rawValue for f in result.fields}
    assert by_code["packCode"] == "DEMPB01ABCDEFGJ1A1234567"
    assert by_code["productionDate"] == "2026-10-15"
    assert "ratedCapacity" not in by_code  # null 字段不产出


def test_content_as_parts(qwen_settings, monkeypatch):
    payload = json.dumps({"fields": {"manufacturer": "某厂商"}}, ensure_ascii=False)
    _patch_post(monkeypatch, resp=_FakeResp(
        body=_ok_body([{"type": "text", "text": payload}])))
    result = qwen_vl.QwenVlOcrAdapter().recognize(_jpeg_bytes(), FIELD_CODES)
    assert result.status == "SUCCEEDED"
    assert result.fields[0].fieldCode == "manufacturer"


def test_unparseable_output_kept_as_raw(qwen_settings, monkeypatch):
    _patch_post(monkeypatch, resp=_FakeResp(body=_ok_body("图片模糊，无法识别")))
    result = qwen_vl.QwenVlOcrAdapter().recognize(_jpeg_bytes(), FIELD_CODES)
    assert result.status == "FAILED"
    assert result.fields == []
    assert result.errorCode == "OCR_OUTPUT_UNPARSEABLE"
    assert result.rawText == "图片模糊，无法识别"  # 留痕供人工参考


def test_http_error_raises_retryable(qwen_settings, monkeypatch):
    _patch_post(monkeypatch, resp=_FakeResp(status_code=429, text="Throttling"))
    with pytest.raises(OcrError, match="HTTP 429"):
        qwen_vl.QwenVlOcrAdapter().recognize(_jpeg_bytes(), FIELD_CODES)


def test_network_error_raises_retryable(qwen_settings, monkeypatch):
    _patch_post(monkeypatch, exc=qwen_vl.httpx.ConnectTimeout("timeout"))
    with pytest.raises(OcrError, match="调用失败"):
        qwen_vl.QwenVlOcrAdapter().recognize(_jpeg_bytes(), FIELD_CODES)


def test_missing_api_key_fails_fast(monkeypatch):
    monkeypatch.delenv("QWEN_API_KEY", raising=False)
    get_settings.cache_clear()
    try:
        with pytest.raises(OcrError, match="QWEN_API_KEY 未配置"):
            qwen_vl.QwenVlOcrAdapter().recognize(_jpeg_bytes(), FIELD_CODES)
    finally:
        get_settings.cache_clear()


# ---------- packCode 确定性矫正（模型误取"产品型号"的高频错误） ----------

def test_rescue_pack_code_from_raw_text(qwen_settings, monkeypatch):
    """模型把型号填进 packCode，rawText 有唯一 24 位编码 → 矫正。"""
    content = json.dumps({
        "rawText": "中航锂电科技有限公司\n产品型号 GACBEYD2005\n"
                   "电池包编码 0B5PEH1000A82JC050100129",
        "fields": {"packCode": "GACBEYD2005", "manufacturer": "中航锂电科技有限公司"},
    }, ensure_ascii=False)
    _patch_post(monkeypatch, resp=_FakeResp(body=_ok_body(content)))
    result = qwen_vl.QwenVlOcrAdapter().recognize(_jpeg_bytes(), FIELD_CODES)
    by_code = {f.fieldCode: f.rawValue for f in result.fields}
    assert by_code["packCode"] == "0B5PEH1000A82JC050100129"


def test_no_rescue_when_multiple_candidates(qwen_settings, monkeypatch):
    """rawText 有多个 24 位候选 → 不猜，保持原值交人工。"""
    content = json.dumps({
        "rawText": "编码A 0B5PEH1000A82JC050100129 编码B 0B5PEH1000A82JC050100130",
        "fields": {"packCode": "GACBEYD2005"},
    }, ensure_ascii=False)
    _patch_post(monkeypatch, resp=_FakeResp(body=_ok_body(content)))
    result = qwen_vl.QwenVlOcrAdapter().recognize(_jpeg_bytes(), FIELD_CODES)
    by_code = {f.fieldCode: f.rawValue for f in result.fields}
    assert by_code["packCode"] == "GACBEYD2005"  # 保持原样，由校验 WARNING 引导人工


def test_no_rescue_when_model_code_valid(qwen_settings, monkeypatch):
    """模型给出的编码已是 24 位 → 不动。"""
    content = json.dumps({
        "rawText": "电池包编码 DEMPB01ABCDEFGJ1A1234567",
        "fields": {"packCode": "DEMPB01ABCDEFGJ1A1234567"},
    }, ensure_ascii=False)
    _patch_post(monkeypatch, resp=_FakeResp(body=_ok_body(content)))
    result = qwen_vl.QwenVlOcrAdapter().recognize(_jpeg_bytes(), FIELD_CODES)
    by_code = {f.fieldCode: f.rawValue for f in result.fields}
    assert by_code["packCode"] == "DEMPB01ABCDEFGJ1A1234567"


def test_no_rescue_from_longer_token(qwen_settings, monkeypatch):
    """26 位长串不得截出 24 位候选（边界防误配）。"""
    content = json.dumps({
        "rawText": "序列号 SVLPB01260350GAC1203456XX",
        "fields": {"packCode": "SHORT"},
    }, ensure_ascii=False)
    _patch_post(monkeypatch, resp=_FakeResp(body=_ok_body(content)))
    result = qwen_vl.QwenVlOcrAdapter().recognize(_jpeg_bytes(), FIELD_CODES)
    by_code = {f.fieldCode: f.rawValue for f in result.fields}
    assert by_code["packCode"] == "SHORT"
