"""对象存储抽象（架构 §6.2）：业务代码只依赖本协议，物理路径不出库。"""
from typing import Protocol


class StorageService(Protocol):
    def put(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> None:
        """写入对象。key 由服务端生成（架构 §6.2 布局）。"""
        ...

    def get(self, key: str) -> bytes:
        ...

    def delete(self, key: str) -> None:
        ...

    def exists(self, key: str) -> bool:
        ...


def get_storage() -> StorageService:
    """按配置返回存储实现：s3（MinIO/云 OSS）或 local（开发/测试）。"""
    from app.core.config import get_settings
    settings = get_settings()
    if settings.storage_backend == "s3":
        from app.infra.storage.s3 import S3Storage
        return S3Storage(settings.s3_endpoint, settings.s3_bucket,
                         settings.s3_access_key, settings.s3_secret_key)
    from app.infra.storage.local import LocalStorage
    return LocalStorage(settings.local_storage_dir)
