"""数据库引擎与会话（架构 §6：SQLAlchemy 2.0，PostgreSQL / SQLite 可切换）。"""
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


def _build_engine():
    url = get_settings().database_url
    kwargs: dict = {"pool_pre_ping": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    return create_engine(url, **kwargs)


engine = _build_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db():
    db: Session = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def register_models() -> None:
    """导入全部模型模块，确保 metadata 完整（Alembic 与建表共用）。"""
    from app.domain.audit import models as _audit          # noqa: F401
    from app.domain.exception import models as _exception  # noqa: F401
    from app.domain.image import models as _image          # noqa: F401
    from app.domain.ocr import models as _ocr              # noqa: F401
    from app.domain.report import models as _report        # noqa: F401
    from app.domain.robot_device import models as _robot   # noqa: F401
    from app.domain.task import models as _task            # noqa: F401
    from app.domain.user import models as _user            # noqa: F401
