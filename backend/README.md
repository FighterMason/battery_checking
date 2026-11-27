# 电池包入库报告系统 — 后端

FastAPI 单体后端。架构与纪律见 `docs/architecture/技术架构设计.md`，接口契约见 `docs/api/`。

## 本地开发

```bash
pip install -e ".[dev]"
alembic upgrade head
python scripts/init_demo.py
uvicorn app.main:app --reload --port 8000
```

默认使用 SQLite + 本地文件存储（`STORAGE_BACKEND=local`），无需外部依赖；
连接 MinIO/PostgreSQL 时通过环境变量切换（见根目录 `.env.example`）。

## 测试

```bash
pytest
```
