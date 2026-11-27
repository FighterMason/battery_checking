"""测试环境引导：在导入应用前固定环境变量（SQLite + 本地存储 + 内联 Worker）。"""
import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="battery-test-")

os.environ.update({
    "DATABASE_URL": f"sqlite:///{_tmp}/test.db",
    "STORAGE_BACKEND": "local",
    "LOCAL_STORAGE_DIR": f"{_tmp}/storage",
    "WORKER_INLINE": "true",
    "JWT_SECRET": "test-secret",
    "ADMIN_INITIAL_PASSWORD": "Test@123456",
    "OCR_ENGINE": "MOCK",
})

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.bootstrap import init_base_data  # noqa: E402
from app.infra.db import Base, SessionLocal, engine, register_models  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def fake_pdf_renderer():
    """开发机无 pango：全部测试用最小合法 PDF 替代真实渲染。

    真实 WeasyPrint 渲染在 Docker 环境（含 pango + 中文字体）验证。
    """
    import app.domain.report.service as report_service_mod
    original = report_service_mod.renderer.render_pdf
    report_service_mod.renderer.render_pdf = (
        lambda *a, **kw: b"%PDF-1.4 fake-demo-report")
    yield
    report_service_mod.renderer.render_pdf = original


@pytest.fixture(scope="session")
def client():
    register_models()
    Base.metadata.create_all(engine)
    db = SessionLocal()
    seed = init_base_data(db)
    db.commit()
    db.close()

    from app.main import app
    with TestClient(app) as c:
        c.seed = seed  # type: ignore[attr-defined]
        yield c


@pytest.fixture(scope="session")
def admin_headers(client):
    resp = client.post("/api/v1/auth/login",
                       json={"username": "admin", "password": "Test@123456"})
    assert resp.status_code == 200, resp.text
    token = resp.json()["data"]["accessToken"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="session")
def robot_headers(client):
    token = client.seed["robotToken"]
    assert token, "初始化应返回机器人凭证"
    return {"Authorization": f"Bearer {token}"}
