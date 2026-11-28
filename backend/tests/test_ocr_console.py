"""OCR 测试台接口测试（不真实调用云 API）。

覆盖：配置视图密钥掩码、测试接口成功/引擎错误、权限拦截、非法文件拒绝。
"""
import io

from PIL import Image

from app.core.config import get_settings


def _jpeg_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (120, 90), (30, 60, 90)).save(buf, format="JPEG")
    return buf.getvalue()


def _upload(client, headers, **data):
    return client.post(
        "/api/v1/settings/ocr/test",
        files={"file": ("nameplate.jpg", _jpeg_bytes(), "image/jpeg")},
        data=data,
        headers=headers,
    )


def test_ocr_config_masks_key(client, admin_headers, monkeypatch):
    monkeypatch.setenv("QWEN_API_KEY", "sk-abcdef1234567890")
    get_settings.cache_clear()
    try:
        resp = client.get("/api/v1/settings/ocr", headers=admin_headers)
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["apiKeyConfigured"] is True
        assert data["apiKeyMasked"] == "sk-abc****7890"
        assert "sk-abcdef1234567890" not in resp.text  # 明文永不出现
    finally:
        get_settings.cache_clear()


def test_ocr_test_success_mock_engine(client, admin_headers):
    """测试环境 OCR_ENGINE=MOCK：测试台原样走当前引擎，返回演示字段。"""
    resp = _upload(client, admin_headers)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["status"] == "SUCCEEDED"
    assert data["engineCode"] == "DEMO_OCR"
    by_code = {f["fieldCode"]: f for f in data["fields"]}
    assert by_code["packCode"]["validationStatus"] == "VALID"  # Mock 产出合法 24 位码
    assert by_code["manufacturer"]["fieldName"] == "制造商"


def test_ocr_test_qwen_error_maps_503(client, admin_headers, monkeypatch):
    """QWEN_VL 引擎调用失败 → 503 OCR_SERVICE_UNAVAILABLE（可重试）。"""
    from app.domain.ocr.adapters import qwen_vl
    from app.domain.ocr.adapters.base import OcrError

    monkeypatch.setenv("OCR_ENGINE", "QWEN_VL")
    monkeypatch.setenv("QWEN_API_KEY", "sk-test")
    get_settings.cache_clear()

    def boom(self, image_bytes, field_codes):
        raise OcrError("模拟云服务不可用")
    monkeypatch.setattr(qwen_vl.QwenVlOcrAdapter, "recognize", boom)
    try:
        resp = _upload(client, admin_headers)
        assert resp.status_code == 503
        assert resp.json()["code"] == "OCR_SERVICE_UNAVAILABLE"
    finally:
        get_settings.cache_clear()


def test_ocr_test_rejects_bad_file(client, admin_headers):
    resp = client.post(
        "/api/v1/settings/ocr/test",
        files={"file": ("x.jpg", b"not-an-image", "image/jpeg")},
        headers=admin_headers,
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "IMAGE_FILE_CORRUPTED"


def test_ocr_test_requires_admin(client):
    resp = client.post("/api/v1/auth/login",
                       json={"username": "operator", "password": "Test@123456"})
    headers = {"Authorization": f"Bearer {resp.json()['data']['accessToken']}"}
    assert _upload(client, headers).status_code == 403
    assert client.get("/api/v1/settings/ocr", headers=headers).status_code == 403
