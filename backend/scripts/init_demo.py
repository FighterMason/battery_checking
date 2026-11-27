"""Demo 初始化脚本（需求 §17.1/§20）：建表 + 基础用户 + 机器人。

用法：
    python scripts/init_demo.py

机器人明文凭证仅在首次初始化时打印一次，请立即保存（需求 §8.9）。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.bootstrap import init_base_data
from app.core.config import get_settings
from app.infra.db import SessionLocal, engine, register_models, Base


def main() -> None:
    settings = get_settings()
    register_models()
    Base.metadata.create_all(engine)  # 与 alembic 0001 等价；正式环境用 alembic upgrade head

    db = SessionLocal()
    try:
        result = init_base_data(db)
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

    print("初始化完成")
    print(f"  数据库: {settings.database_url}")
    print(f"  存储后端: {settings.storage_backend}")
    if result["users"]:
        print(f"  新建用户: {', '.join(result['users'])}"
              f"（初始密码为 ADMIN_INITIAL_PASSWORD 配置值，登录后请立即修改）")
    else:
        print("  用户已存在，跳过")
    if result["robotToken"]:
        print(f"  机器人: {result['robotCode']}")
        print(f"  设备凭证（仅此一次显示，请立即保存）: {result['robotToken']}")
    else:
        print(f"  机器人 {result['robotCode']} 已存在，凭证未变更")


if __name__ == "__main__":
    main()
